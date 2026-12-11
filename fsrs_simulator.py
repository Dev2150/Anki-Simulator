# Anki Simulator Add-on for Anki - Native FSRS integration

from datetime import date, timedelta
from itertools import accumulate
from typing import Any, Dict, List, Optional, Union

try:
    from anki import scheduler_pb2
    from anki.decks import DeckId
except ImportError:
    scheduler_pb2 = None
    DeckId = int


def is_fsrs_supported(mw) -> bool:
    if scheduler_pb2 is None or getattr(mw, "col", None) is None:
        return False
    backend = getattr(mw.col, "_backend", None)
    return (
        hasattr(scheduler_pb2, "SimulateFsrsReviewRequest")
        and hasattr(scheduler_pb2, "SimulateFsrsReviewResponse")
        and backend is not None
        and hasattr(backend, "simulate_fsrs_review_raw")
        and hasattr(mw.col.decks, "get_deck_configs_for_update")
    )


def _escape_search_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')


def _fsrs_params(config) -> List[float]:
    for attr in ("fsrs_params_6", "fsrs_params_5", "fsrs_params_4"):
        vals = list(getattr(config, attr, ()))
        if vals:
            return vals
    return []


def _optional_limit_value(limits, names: tuple) -> Optional[int]:
    for name in names:
        if not hasattr(limits, name):
            continue
        try:
            if hasattr(limits, "HasField") and limits.HasField(name):
                return int(getattr(limits, name))
        except Exception:
            pass
        try:
            value = getattr(limits, name)
            if isinstance(value, (int, float)) and value > 0:
                return int(value)
        except Exception:
            pass
    return None


def _today_override_value(mw, limits, names: tuple) -> Optional[int]:
    today = None
    try:
        today = int(mw.col.sched.today)
    except Exception:
        pass
    for name in names:
        if not hasattr(limits, name):
            continue
        try:
            obj = getattr(limits, name)
            limit = int(getattr(obj, "limit", 0))
            day = int(getattr(obj, "today", -1))
            if limit > 0 and (today is None or day == today):
                return limit
        except Exception:
            pass
    return None


def _effective_daily_limits(mw, data, config) -> tuple:
    new_limit = int(config.new_per_day)
    review_limit = int(config.reviews_per_day or 200)
    try:
        limits = data.current_deck.limits
        new_override = _optional_limit_value(
            limits, ("new_limit", "new_per_day", "new_cards_per_day")
        )
        review_override = _optional_limit_value(
            limits, ("review_limit", "reviews_per_day", "max_reviews_per_day")
        )
        today_new = _today_override_value(
            mw, limits, ("new_limit_today", "today_new_limit")
        )
        today_review = _today_override_value(
            mw, limits, ("review_limit_today", "today_review_limit")
        )
        if new_override is not None:
            new_limit = new_override
        if review_override is not None:
            review_limit = review_override
        if today_new is not None:
            new_limit = today_new
        if today_review is not None:
            review_limit = today_review
    except Exception:
        pass
    return new_limit, review_limit


def load_fsrs_deck_state(mw, did: int) -> Optional[Dict[str, Any]]:
    if not is_fsrs_supported(mw):
        return None
    data = mw.col.decks.get_deck_configs_for_update(DeckId(int(did)))
    conf_id = data.current_deck.config_id
    outer = next((x.config for x in data.all_config if x.config.id == conf_id), None)
    if outer is None:
        return None
    config = outer.config

    deck_retention = None
    try:
        if data.current_deck.limits.HasField("desired_retention"):
            deck_retention = data.current_deck.limits.desired_retention
    except Exception:
        pass

    desired_raw = (
        deck_retention
        if deck_retention is not None
        else getattr(config, "desired_retention", 0.9)
    )
    desired_pct = float(desired_raw or 0.9) * 100.0
    desired_pct = max(70.0, min(99.0, desired_pct))

    new_limit, review_limit = _effective_daily_limits(mw, data, config)
    easy_days = list(getattr(config, "easy_days_percentages", ()))
    if len(easy_days) != 7:
        easy_days = [0.0] * 7

    return {
        "fsrs_enabled": bool(getattr(data, "fsrs", False)),
        "params": _fsrs_params(config),
        "desired_retention": desired_pct,
        "new_per_day": new_limit,
        "reviews_per_day": review_limit,
        "max_interval": int(getattr(config, "maximum_review_interval", 36500) or 36500),
        "learning_step_count": len(getattr(config, "learn_steps", ())),
        "relearning_step_count": len(getattr(config, "relearn_steps", ())),
        "easy_days_percentages": easy_days,
        "review_order": int(getattr(config, "review_order", 0)),
        "historical_retention": float(
            getattr(config, "historical_retention", 0.9) or 0.9
        ),
        "new_cards_ignore_review_limit": bool(
            getattr(data, "new_cards_ignore_review_limit", False)
        ),
        "suspend_leeches": int(getattr(config, "leech_action", 1)) == 0,
        "leech_threshold": int(getattr(config, "leech_threshold", 8) or 8),
    }


def build_deck_search(
    mw,
    did: int,
    use_actual_cards: bool,
    include_suspended_new_cards: bool,
    include_overdue_cards: bool,
) -> str:
    if not use_actual_cards:
        return "cid:0"
    deck = mw.col.decks.get(DeckId(int(did)))
    if not deck:
        raise RuntimeError("Could not locate the selected deck.")
    name = _escape_search_text(str(deck["name"]))
    parts = [f'deck:"{name}"']
    if include_suspended_new_cards:
        parts.append("(-is:suspended OR is:new)")
    else:
        parts.append("-is:suspended")
    if not include_overdue_cards:
        parts.append("-(prop:due<0 -is:new)")
    return " ".join(parts)


def _append_proto_uint32(payload: bytes, field_number: int, value: int) -> bytes:
    def encode_varint(number: int) -> bytes:
        out = bytearray()
        while number > 0x7F:
            out.append((number & 0x7F) | 0x80)
            number >>= 7
        out.append(number)
        return bytes(out)

    tag = field_number << 3
    return payload + encode_varint(tag) + encode_varint(max(0, int(value)))


def build_fsrs_request_bytes(
    state: Dict[str, Any],
    search: str,
    days_to_simulate: int,
    desired_retention_pct: float,
    new_limit: int,
    review_limit: int,
    max_interval: int,
    additional_new_cards: int,
) -> bytes:
    request = scheduler_pb2.SimulateFsrsReviewRequest(
        params=state["params"],
        desired_retention=desired_retention_pct / 100.0,
        deck_size=additional_new_cards,
        days_to_simulate=days_to_simulate,
        new_limit=new_limit,
        review_limit=review_limit,
        max_interval=max_interval,
        search=search,
        new_cards_ignore_review_limit=state["new_cards_ignore_review_limit"],
        easy_days_percentages=state["easy_days_percentages"],
        review_order=state["review_order"],
        historical_retention=state["historical_retention"],
    )

    fields = request.DESCRIPTOR.fields_by_name
    if "learning_step_count" in fields:
        request.learning_step_count = state["learning_step_count"]
    if "relearning_step_count" in fields:
        request.relearning_step_count = state["relearning_step_count"]
    if state["suspend_leeches"]:
        request.suspend_after_lapse_count = state["leech_threshold"]

    raw_request = request.SerializeToString()
    if "learning_step_count" not in fields:
        raw_request = _append_proto_uint32(
            raw_request, 14, state["learning_step_count"]
        )
    if "relearning_step_count" not in fields:
        raw_request = _append_proto_uint32(
            raw_request, 15, state["relearning_step_count"]
        )
    return raw_request


def run_fsrs_simulation_raw(mw, raw_request: bytes):
    raw_response = mw.col._backend.simulate_fsrs_review_raw(raw_request)
    return scheduler_pb2.SimulateFsrsReviewResponse.FromString(raw_response)


def format_fsrs_response(
    response,
    days_to_simulate: int,
    total_number_of_cards: int,
    seconds_per_review: float,
) -> List[Dict[str, Union[str, int, float, bool]]]:
    reviews = list(response.daily_review_count)
    new_cards = list(response.daily_new_count)
    knowledge = list(getattr(response, "accumulated_knowledge_acquisition", ()))

    if len(reviews) < days_to_simulate:
        reviews += [0] * (days_to_simulate - len(reviews))
    if len(new_cards) < days_to_simulate:
        new_cards += [0] * (days_to_simulate - len(new_cards))

    reviews = reviews[:days_to_simulate]
    new_cards = new_cards[:days_to_simulate]
    totals = [r + n for r, n in zip(reviews, new_cards)]

    today = date.today()
    return [
        {
            "x": (today + timedelta(days=index)).isoformat(),
            "y": total_rep,
            "dayNumber": index + 1,
            "accumulate": accum,
            "average": accum / (index + 1),
            "totalNumberOfCards": total_number_of_cards,
            "reviewCount": rev,
            "newCardsAdded": new_c,
            "accumulateNewCards": accum_new,
            "memorizedCount": round(float(knowledge[index]), 1)
            if index < len(knowledge)
            else 0.0,
            "isFsrs": True,
            "timeMinutes": (total_rep * seconds_per_review) / 60.0,
            "accumulateTimeMinutes": (accum * seconds_per_review) / 60.0,
            "averageTimeMinutes": ((accum / (index + 1)) * seconds_per_review) / 60.0,
        }
        for index, (total_rep, rev, accum, new_c, accum_new) in enumerate(
            zip(
                totals,
                reviews,
                accumulate(totals),
                new_cards,
                accumulate(new_cards),
            )
        )
    ]