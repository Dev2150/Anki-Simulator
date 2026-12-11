# Anki Simulator Add-on for Anki
#
# Copyright (C) 2020  GiovanniHenriksen https://github.com/giovannihenriksen
# Copyright (C) 2020  Aristotelis P. https://glutanimate.com/
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see https://www.gnu.org/licenses/.

from datetime import date, timedelta
from random import randint
from typing import Optional, List, Dict, Union
from itertools import accumulate

from .collection_simulator import (
    CARD_STATE_NEW,
    CARD_STATE_LEARNING,
    CARD_STATE_YOUNG,
    CARD_STATE_MATURE,
    CARD_STATE_RELEARN,
    DATE_ARRAY_TYPE,
    CARD_STATES_TYPE,
)

from typing import Literal, Final

ANSWER_WRONG: Final = 0
ANSWER_HARD: Final = 1
ANSWER_GOOD: Final = 2
ANSWER_EASY: Final = 3

REVIEW_ANSWER = Literal[
    0, 1, 2, 3,
]


class ReviewSimulator:
    def __init__(
        self,
        date_array: DATE_ARRAY_TYPE,
        days_to_simulate: int,
        new_cards_per_day: int,
        interval_modifier: int,
        max_reviews_per_day: int,
        learning_steps: List[float],
        lapse_steps: List[float],
        graduating_interval: int,
        new_lapse_interval: int,
        max_interval: int,
        percentages_correct_for_learning_steps: List[int],
        percentages_correct_for_lapse_steps: List[int],
        percentage_good_young: int,
        percentage_good_mature: int,
        percentage_hard_review: int,
        percentage_easy_review: int,
        scheduler_version: int,
        total_number_of_cards: int,
        current_number_mature_cards: int,
        seconds_per_review: float = 10.0,
        current_number_established_cards: int = 0,
        current_number_mastered_cards: int = 0,
    ):
        self.dateArray: DATE_ARRAY_TYPE = date_array
        self.daysToSimulate: int = days_to_simulate
        self.newCardsPerDay: int = new_cards_per_day
        self.intervalModifier: float = interval_modifier
        self.maxReviewsPerDay: int = max_reviews_per_day
        self.learningSteps: List[float] = learning_steps
        self.lapseSteps: List[float] = lapse_steps
        self.graduatingInterval: int = graduating_interval
        self.newLapseInterval: float = new_lapse_interval
        self.maxInterval: int = max_interval
        self.percentagesCorrectForLearningSteps: List[int] = (
            percentages_correct_for_learning_steps
        )
        self.percentagesCorrectForLapseSteps: List[int] = (
            percentages_correct_for_lapse_steps
        )
        self.percentageGoodYoung: int = percentage_good_young
        self.percentageGoodMature: int = percentage_good_mature
        self.percentageHardReview: int = percentage_hard_review
        self.percentageEasyReview: int = percentage_easy_review
        self.schedulerVersion: int = scheduler_version
        self.totalNumberOfCards: int = total_number_of_cards
        self.currentNumberMatureCards: int = current_number_mature_cards
        self.secondsPerReview: float = seconds_per_review
        self.currentNumberEstablishedCards: int = current_number_established_cards
        self.currentNumberMasteredCards: int = current_number_mastered_cards

    def reviewAnswer(self, state: CARD_STATES_TYPE, step: int) -> REVIEW_ANSWER:
        roll = randint(1, 100)
        if state == CARD_STATE_NEW:
            return (
                ANSWER_GOOD
                if roll <= self.percentagesCorrectForLearningSteps[0]
                else ANSWER_WRONG
            )
        elif state == CARD_STATE_LEARNING:
            idx = max(0, min(step, len(self.percentagesCorrectForLearningSteps) - 1))
            return (
                ANSWER_GOOD
                if roll <= self.percentagesCorrectForLearningSteps[idx]
                else ANSWER_WRONG
            )
        elif state == CARD_STATE_RELEARN:
            idx = max(0, min(step, len(self.percentagesCorrectForLapseSteps) - 1))
            return (
                ANSWER_GOOD
                if roll <= self.percentagesCorrectForLapseSteps[idx]
                else ANSWER_WRONG
            )
        elif state == CARD_STATE_YOUNG or state == CARD_STATE_MATURE:
            pct_good = (
                self.percentageGoodYoung
                if state == CARD_STATE_YOUNG
                else self.percentageGoodMature
            )
            if roll <= pct_good:
                return ANSWER_GOOD
            elif roll <= pct_good + self.percentageHardReview:
                return ANSWER_HARD
            elif roll <= pct_good + self.percentageHardReview + self.percentageEasyReview:
                return ANSWER_EASY
            return ANSWER_WRONG
        raise ValueError(f"Unsupported card state: {state}")

    def nextRevInterval(
        self, ivl: int, delay: int, ease: float, answer: REVIEW_ANSWER
    ) -> int:
        if answer == ANSWER_HARD:
            if self.schedulerVersion == 1:
                return int((ivl + delay / 4) * 1.2 * self.intervalModifier)
            return int(ivl * 1.2 * self.intervalModifier)
        elif answer == ANSWER_GOOD:
            return int((ivl + delay / 2) * (ease / 100) * self.intervalModifier)
        elif answer == ANSWER_EASY:
            return int((ivl + delay) * (ease / 100) * self.intervalModifier * 1.3)
        raise ValueError(f"Unsupported review answer: {answer}")

    def adjustedIvl(
        self, state: CARD_STATES_TYPE, day_index: int, ideal_interval: int
    ) -> int:
        # This function is blank for now, but can be used to apply additional review schedules (load balancer, free weekend, etc)
        return ideal_interval

    def simulate(self, controller=None) -> Dict[str, Union[str, int, float]]:
        dayIndex = 0

        matureDeltas: List[int] = []
        establishedDeltas: List[int] = []
        masteredDeltas: List[int] = []
        newCardsPerDayCount: List[int] = []

        while dayIndex < len(self.dateArray):

            if controller:
                controller.day_processed(dayIndex)

            reviewNumber = 0
            daysToAdd = None
            idsDoneToday: List[int] = []
            # some cards may be postponed to the next day. We need to remove them from
            # the current day:
            removeList = []
            matureDeltas.append(0)
            establishedDeltas.append(0)
            masteredDeltas.append(0)
            newCardsPerDayCount.append(0)

            while reviewNumber < len(self.dateArray[dayIndex]):
                if controller and controller.do_cancel:
                    return None

                card = self.dateArray[dayIndex][reviewNumber]
                original_state = card.state
                original_ivl = card.ivl

                # Postpone reviews > max reviews per day to the next day:
                if (
                    card.state == CARD_STATE_YOUNG
                    or card.state == CARD_STATE_MATURE
                    and card.id not in idsDoneToday
                ):
                    if len(idsDoneToday) + 1 > self.maxReviewsPerDay:
                        if (dayIndex + 1) < self.daysToSimulate:
                            card.delay += 1
                            self.dateArray[dayIndex + 1].append(card)
                        removeList.append(reviewNumber)
                        reviewNumber += 1
                        continue
                    idsDoneToday.append(card.id)

                if original_state == CARD_STATE_NEW:
                    newCardsPerDayCount[dayIndex] += 1

                review_answer = self.reviewAnswer(card.state, card.step)
                if card.state == CARD_STATE_NEW:
                    if review_answer == ANSWER_WRONG:
                        # New card was incorrect and will become/remain a learning card.
                        card.state = CARD_STATE_LEARNING
                        card.step = 0
                        daysToAdd = self.adjustedIvl(
                            card.state, dayIndex, int(self.learningSteps[0] / 1440)
                        )
                    elif review_answer == ANSWER_HARD:
                        raise ValueError("No support currently for 'hard' new cards.")
                    elif review_answer == ANSWER_GOOD:
                        if card.step < len(self.learningSteps) - 1:
                            # Unseen card was correct and will become a learning card.
                            card.state = CARD_STATE_LEARNING
                            card.step = card.step + 1
                            daysToAdd = self.adjustedIvl(
                                card.state,
                                dayIndex,
                                int(self.learningSteps[card.step] / 1440),
                            )
                        else:
                            # There are no learning steps. Unseen card was correct and will become a young/mature card.
                            card.ivl = self.adjustedIvl(
                                card.state, dayIndex, self.graduatingInterval
                            )
                            if self.graduatingInterval >= 21:
                                card.state = CARD_STATE_MATURE
                            else:
                                card.state = CARD_STATE_YOUNG
                            daysToAdd = card.ivl
                    elif review_answer == ANSWER_EASY:
                        raise ValueError("No support currently for 'easy' new cards.")
                elif card.state == CARD_STATE_LEARNING:
                    if review_answer == ANSWER_WRONG:
                        # Learning card was incorrect and will become/remain a learning card.
                        card.state = CARD_STATE_LEARNING
                        card.step = 0
                        daysToAdd = self.adjustedIvl(
                            card.state, dayIndex, int(self.learningSteps[0] / 1440)
                        )
                    elif review_answer == ANSWER_HARD:
                        raise ValueError("No support currently for 'hard' learning cards.")
                    elif review_answer == ANSWER_GOOD:
                        if card.step < len(self.learningSteps) - 1:
                            # Learning card was correct and will remain a learning card.
                            card.state = CARD_STATE_LEARNING
                            card.step = card.step + 1
                            daysToAdd = self.adjustedIvl(
                                card.state,
                                dayIndex,
                                int(self.learningSteps[card.step] / 1440),
                            )
                        else:
                            # There are no learning steps left. Learning card was correct and will become a
                            # young/mature card.
                            card.ivl = self.adjustedIvl(
                                card.state, dayIndex, self.graduatingInterval
                            )
                            if self.graduatingInterval >= 21:
                                card.state = CARD_STATE_MATURE
                            else:
                                card.state = CARD_STATE_YOUNG
                            daysToAdd = card.ivl
                    elif review_answer == ANSWER_EASY:
                        raise ValueError("No support currently for 'easy' learning cards.")
                elif card.state == CARD_STATE_RELEARN:
                    if review_answer == ANSWER_WRONG:
                        # Relearn card was incorrect and will remain a relearn card.
                        card.state = CARD_STATE_RELEARN
                        card.step = 0
                        card.ivl = max(
                            int(card.ivl * self.newLapseInterval), 1
                        )  # 1 is the minimum interval
                        daysToAdd = self.adjustedIvl(
                            card.state, dayIndex, int(self.lapseSteps[0] / 1440)
                        )
                    elif review_answer == ANSWER_HARD:
                        raise ValueError("No support currently for 'hard' relearn cards.")
                    elif review_answer == ANSWER_GOOD:
                        if card.step < len(self.lapseSteps) - 1:
                            # Relearn card was correct and will remain a relearn card.
                            card.state = CARD_STATE_RELEARN
                            card.step = card.step + 1
                            daysToAdd = self.adjustedIvl(
                                card.state,
                                dayIndex,
                                int(self.lapseSteps[card.step] / 1440),
                            )
                        else:
                            # Relearn card was correct and will become a young/mature card.
                            card.ivl = self.adjustedIvl(
                                CARD_STATE_YOUNG, dayIndex, card.ivl
                            )
                            if card.ivl >= 21:
                                card.state = CARD_STATE_MATURE
                            else:
                                card.state = CARD_STATE_YOUNG
                            daysToAdd = card.ivl
                    elif review_answer == ANSWER_EASY:
                        raise ValueError("No support currently for 'easy' relearn cards.")
                elif card.state == CARD_STATE_YOUNG or card.state == CARD_STATE_MATURE:
                    if review_answer == ANSWER_WRONG:
                        card.state = CARD_STATE_RELEARN
                        card.step = 0
                        card.delay = 0
                        card.ease = max(card.ease - 20, 130)
                        card.ivl = max(int(card.ivl * self.newLapseInterval), 1)
                        daysToAdd = self.adjustedIvl(
                            card.state, dayIndex, int(self.lapseSteps[0] / 1440)
                        )
                    elif review_answer == ANSWER_HARD:
                        idealInterval = self.nextRevInterval(
                            card.ivl, card.delay, card.ease, ANSWER_HARD
                        )
                        adjustedInterval = self.adjustedIvl(
                            card.state, dayIndex, idealInterval
                        )
                        card.ivl = min(
                            max(adjustedInterval, card.ivl + 1), self.maxInterval
                        )
                        card.delay = 0
                        card.ease = max(card.ease - 15, 130)
                        if card.ivl >= 21:
                            card.state = CARD_STATE_MATURE
                        daysToAdd = card.ivl
                    elif review_answer == ANSWER_GOOD:
                        idealInterval = self.nextRevInterval(
                            card.ivl, card.delay, card.ease, ANSWER_GOOD
                        )
                        adjustedInterval = self.adjustedIvl(
                            card.state, dayIndex, idealInterval
                        )
                        card.ivl = min(
                            max(adjustedInterval, card.ivl + 1), self.maxInterval
                        )
                        card.delay = 0
                        if card.ivl >= 21:
                            card.state = CARD_STATE_MATURE
                        daysToAdd = card.ivl
                    elif review_answer == ANSWER_EASY:
                        idealInterval = self.nextRevInterval(
                            card.ivl, card.delay, card.ease, ANSWER_EASY
                        )
                        adjustedInterval = self.adjustedIvl(
                            card.state, dayIndex, idealInterval
                        )
                        card.ivl = min(
                            max(adjustedInterval, card.ivl + 1), self.maxInterval
                        )
                        card.delay = 0
                        card.ease = card.ease + 15
                        if card.ivl >= 21:
                            card.state = CARD_STATE_MATURE
                        daysToAdd = card.ivl

                if original_state != CARD_STATE_MATURE and card.state == CARD_STATE_MATURE:
                    matureDeltas[dayIndex] += 1
                elif original_state == CARD_STATE_MATURE and card.state != CARD_STATE_MATURE:
                    matureDeltas[dayIndex] -= 1

                was_established = original_state == CARD_STATE_MATURE and original_ivl > 85
                is_established = card.state == CARD_STATE_MATURE and card.ivl > 85
                if not was_established and is_established:
                    establishedDeltas[dayIndex] += 1
                elif was_established and not is_established:
                    establishedDeltas[dayIndex] -= 1

                was_mastered = original_state == CARD_STATE_MATURE and original_ivl > 365
                is_mastered = card.state == CARD_STATE_MATURE and card.ivl > 365
                if not was_mastered and is_mastered:
                    masteredDeltas[dayIndex] += 1
                elif was_mastered and not is_mastered:
                    masteredDeltas[dayIndex] -= 1

                if (
                    daysToAdd is not None
                    and (dayIndex + daysToAdd) < self.daysToSimulate
                ):
                    self.dateArray[dayIndex + daysToAdd].append(card)

                reviewNumber += 1

            # We will now remove all postponed reviews from their original day:
            for index in sorted(removeList, reverse=True):
                del self.dateArray[dayIndex][index]

            dayIndex += 1

        today = date.today()

        totalCardsPerDay = [len(day) for day in self.dateArray]
        matureDeltas[0] += self.currentNumberMatureCards
        establishedDeltas[0] += self.currentNumberEstablishedCards
        masteredDeltas[0] += self.currentNumberMasteredCards
        return [
            {
                "x": (today + timedelta(days=index)).isoformat(),
                "y": reviews,
                "dayNumber": (index + 1),
                "accumulate": accum,
                "average": accum / (index + 1),
                "totalNumberOfCards": self.totalNumberOfCards,
                "matureCount": matureCount,
                "establishedCount": establishedCount,
                "masteredCount": masteredCount,
                "newCardsAdded": newCardsAdded,
                "accumulateNewCards": accumNewCards,
                "timeMinutes": (reviews * self.secondsPerReview) / 60.0,
                "accumulateTimeMinutes": (accum * self.secondsPerReview) / 60.0,
                "averageTimeMinutes": ((accum / (index + 1)) * self.secondsPerReview) / 60.0,
            }
            for index, (
                reviews,
                accum,
                matureCount,
                establishedCount,
                masteredCount,
                newCardsAdded,
                accumNewCards,
            ) in enumerate(
                zip(
                    totalCardsPerDay,
                    accumulate(totalCardsPerDay),
                    accumulate(matureDeltas),
                    accumulate(establishedDeltas),
                    accumulate(masteredDeltas),
                    newCardsPerDayCount,
                    accumulate(newCardsPerDayCount),
                )
            )
        ]  # Returns the number of reviews for each day
