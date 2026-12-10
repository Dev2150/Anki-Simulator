/*
Anki Simulator Add-on for Anki

Copyright (C) 2020  GiovanniHenriksen https://github.com/giovannihenriksen
Copyright (C) 2020  Aristotelis P. https://glutanimate.com/

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU Affero General Public License as
published by the Free Software Foundation, either version 3 of the
License, or (at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU Affero General Public License for more details.

You should have received a copy of the GNU Affero General Public License
along with this program.  If not, see https://www.gnu.org/licenses/.
*/

let chart;
let ctx;
let showExpectedTime = true;

function formatMinutes(minutes) {
  if (minutes < 60) {
    return Math.round(minutes * 10) / 10 + " min";
  }
  let totalRoundedMinutes = Math.round(minutes);
  let hours = Math.floor(totalRoundedMinutes / 60);
  let mins = totalRoundedMinutes % 60;
  return (
    hours +
    "h " +
    mins +
    "m (" +
    Math.round(minutes * 10) / 10 +
    " min)"
  );
}

function initializeChart(isNightMode = false) {
  if (isNightMode) {
    Chart.defaults.global.defaultFontColor = "white";
    Chart.defaults.scale.gridLines.color = "rgba(255, 255, 255, 0.2)";
    Chart.defaults.scale.gridLines.zeroLineColor = "rgba(255, 255, 255, 0.25)";
    Chart.defaults.global.tooltips.backgroundColor = "rgba(255, 255, 255, 0.9)";
    Chart.defaults.global.tooltips.bodyFontColor = "rgba(0, 0, 0, 1)";
    Chart.defaults.global.tooltips.titleFontColor = "rgba(0, 0, 0, 1)";
    Chart.defaults.global.tooltips.footerFontColor = "rgba(0, 0, 0, 1)";
  }

  ctx = document.getElementById("chart");
  chart = new Chart(ctx, {
    type: "line",
    options: {
      responsive: true,
      maintainAspectRatio: false,
      tooltips: {
        mode: "nearest",
        intersect: false,
        callbacks: {
          label: function(tooltipItem, data) {
            var dataset = data.datasets[tooltipItem.datasetIndex];
            var datasetLabel = dataset.label || "";
            var dayData = dataset.data[tooltipItem.index];
            var prefix = datasetLabel ? datasetLabel + ": " : "";
            if (showExpectedTime) {
              return (
                prefix +
                formatMinutes(dayData.timeMinutes) +
                " (" +
                dayData.count +
                " repetitions)"
              );
            }
            return prefix + dayData.count;
          },
          afterLabel: function(tooltipItem, data) {
            var datasetData = data.datasets[tooltipItem.datasetIndex].data;
            var dayIndex = tooltipItem.index;
            var dayData = datasetData[dayIndex];
            var maturePct =
              dayData.totalNumberOfCards > 0
                ? Math.round(
                    (100 * dayData.matureCount) / dayData.totalNumberOfCards
                  )
                : 0;
            var newCardsAdded =
              dayData.newCardsAdded !== undefined ? dayData.newCardsAdded : 0;
            var accumulateNewCards =
              dayData.accumulateNewCards !== undefined
                ? dayData.accumulateNewCards
                : 0;
            if (showExpectedTime) {
              return (
                "Day: " +
                dayData.dayNumber +
                "\nTotal time expected so far: " +
                formatMinutes(dayData.accumulateTimeMinutes) +
                "\nAverage time/day expected so far: " +
                formatMinutes(dayData.averageTimeMinutes) +
                "\nΣ repetitions so far: " +
                dayData.accumulate +
                "\nNew cards added: " +
                newCardsAdded +
                " (" + accumulateNewCards +  " so far)" +
                "\nMature cards (interval>21d): " +
                dayData.matureCount +
                "/" +
                dayData.totalNumberOfCards +
                " (" +
                maturePct +
                "%)"
              );
            }
            return (
              "Day: " +
              dayData.dayNumber +
              "\nTotal repetitions so far: " +
              dayData.accumulate +
              "\nAverage repetitions so far: " +
              Math.round(dayData.average) +
              "\nNew cards added: " +
              newCardsAdded +
              " (Total so far: " +
              accumulateNewCards +
              ")" +
              "\nMature cards (interval > 21d): " +
              dayData.matureCount +
              "/" +
              dayData.totalNumberOfCards +
              " (" +
              maturePct +
              "%)"
            );
          }
        }
      },
      hover: {
        mode: "nearest",
        intersect: false
      },
      scales: {
        xAxes: [
          {
            type: "time",
            distribution: "linear",
            time: {
              minUnit: "day"
            },
            position: "bottom",
            ticks: {
              maxTicksLimit: 12,
              fontSize: 14
            }
          }
        ],
        yAxes: [
          {
            ticks: {
              fontSize: 14,
              beginAtZero: true,
              precision: showExpectedTime ? undefined : 0
            },
            scaleLabel: {
              display: true,
              labelString: showExpectedTime
                ? "Expected time (minutes)"
                : "Number of repetitions",
              fontSize: 16,
              padding: 12
            }
          }
        ]
      }
    }
  });
}

function newDataSet(dataAsJSON) {
  let chartColors = [
    "rgb(255, 99, 132)",
    "rgb(255, 159, 64)",
    "rgb(255, 205, 86)",
    "rgb(75, 192, 192)",
    "rgb(54, 162, 235)",
    "rgb(153, 102, 255)",
    "rgb(201, 203, 207)"
  ];
  let color = chartColors[chart.data.datasets.length % chartColors.length];
  let parsedData = JSON.parse(dataAsJSON);
  let label = parsedData[0];
  let data = parsedData[1].map(function(point) {
    let copy = Object.assign({}, point);
    if (copy.count === undefined) {
      copy.count = copy.y;
    }
    copy.y = showExpectedTime ? copy.timeMinutes : copy.count;
    return copy;
  });
  let newDataset = {
    label: label,
    backgroundColor: color,
    borderColor: color,
    data: data,
    fill: false,
    pointRadius: parsedData.length > 1 ? 0 : 4,
    pointHoverRadius: 4
  };
  chart.data.datasets.push(newDataset);
  chart.update();
}

function setShowExpectedTime(enabled) {
  showExpectedTime = !!enabled;
  chart.options.scales.yAxes[0].scaleLabel.labelString = showExpectedTime
    ? "Expected time (minutes)"
    : "Number of repetitions";
  chart.options.scales.yAxes[0].ticks.precision = showExpectedTime
    ? undefined
    : 0;
  chart.data.datasets.forEach(function(dataset) {
    dataset.data.forEach(function(point) {
      point.y = showExpectedTime ? point.timeMinutes : point.count;
    });
  });
  chart.update();
}

function clearLastDataset() {
  chart.data.datasets.splice(-1, 1);
  chart.update();
}