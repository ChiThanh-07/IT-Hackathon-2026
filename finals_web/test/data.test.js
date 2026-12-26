// Mỗi bộ dữ liệu chạy trong một luồng riêng, tối đa bốn luồng cùng lúc.
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { Worker, isMainThread, parentPort, workerData } from "node:worker_threads";
import { check, fromResult, readProblem, toResult } from "../js/plan.js";
import { solve } from "../js/solver.js";

const folder = new URL("../data/", import.meta.url);
const FREE = { mode: "free", maxLayers: null, maxSets: null, tableLength: null, angles: {} };
const SETTINGS = [FREE, { ...FREE, mode: "one", maxSets: 3, maxLayers: 50 }, { ...FREE, mode: "set", maxSets: 1 }];

if (isMainThread) {
  const files = readdirSync(folder);
  test("10 bộ dữ liệu của ban tổ chức", { concurrency: 4 }, async (group) => {
    assert.equal(files.length, 10);
    await Promise.all(files.map((file) => group.test(file, async () => {
      const outcome = await new Promise((resolve, reject) => {
        new Worker(fileURLToPath(import.meta.url), { workerData: file }).on("message", resolve).on("error", reject);
      });
      // Đi qua JSON kết quả rồi đọc lại, đúng như ban giám khảo kiểm tra.
      for (const { plans, errors } of outcome) {
        assert.ok(plans >= 3);
        assert.deepEqual(errors, []);
      }
    })));
  });
} else {
  const problem = readProblem(JSON.parse(readFileSync(new URL(workerData, folder), "utf8")));
  parentPort.postMessage(SETTINGS.map((settings) => {
    const plans = solve(problem, settings);
    return { plans: plans.length, errors: plans.flatMap((plan) => {
      const { markers, errors } = fromResult(problem, JSON.parse(JSON.stringify(toResult(problem, plan.markers))));
      return check(problem, markers, settings, { errors }).errors;
    }) };
  }));
}
