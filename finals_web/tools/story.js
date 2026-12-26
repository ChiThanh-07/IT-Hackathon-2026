// Tính lại số liệu cho trang giới thiệu từ một mã hàng thật: node tools/story.js
// Chạy lại sau khi thay thuật toán, để trang giới thiệu khớp với phần mềm.
import { readFileSync, writeFileSync } from "node:fs";
import { check, readProblem } from "../js/plan.js";
import { solve } from "../js/solver.js";

const name = "PPJ-QJM-002-100CT";
const settings = { mode: "free", maxLayers: null, maxSets: null, tableLength: null, angles: {} };
const problem = readProblem(JSON.parse(readFileSync(new URL(`../data/${name}.json`, import.meta.url), "utf8")));
const { markers, report } = solve(problem, settings).map((plan) => ({ ...plan, report: check(problem, plan.markers, settings) }))
  .filter((plan) => plan.report.valid).sort((a, b) => b.report.efficiency - a.report.efficiency)[0];
const { counts, length, efficiency } = report.rows[0];
const round = (value) => Number(value.toFixed(4));
writeFileSync(new URL("../js/story.json", import.meta.url), JSON.stringify({
  name, counts, length, efficiency, spreads: markers[0].spreads,
  order: { products: report.products, markers: markers.length, spreads: report.spreads },
  placed: markers[0].placed.map(({ type, set, turned, x, y }) => ({ type, set, turned, x: round(x), y: round(y) })),
}));
