import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { check, fromResult, markerLength, overlaps, readProblem, toResult } from "../js/plan.js";
import { nest, setsFrom, solve } from "../js/solver.js";

const FREE = { mode: "free", maxLayers: null, maxSets: null, tableLength: null, angles: {} };
const rectangle = (w, h) => [[0, 0], [w, 0], [w, h], [0, h]];
const piece = (type, x, y, turned = false, set = 1) => ({ type, set, turned, x, y, locked: false });

// Ví dụ 1 ở mục 3.3 của đề.
const example = { W: 1500, order: { S: 60, M: 30 }, pieces: [
  { id: "R1", size: "S", quantity: 1, vertices: rectangle(60, 80) },
  { id: "R1", size: "M", quantity: 1, vertices: rectangle(64, 84) }] };
const answer = () => ({ markers: [{ marker_id: 1, spreads: [30] }], placements: [
  { marker_id: 1, set_id: 1, size: "S", piece_id: "R1", vertices: [[0, 0], [60, 0], [60, 80], [0, 80]] },
  { marker_id: 1, set_id: 2, size: "S", piece_id: "R1", vertices: [[120, 80], [60, 80], [60, 0], [120, 0]] },
  { marker_id: 1, set_id: 3, size: "M", piece_id: "R1", vertices: [[120, 0], [184, 0], [184, 84], [120, 84]] }] });
const judge = (result, settings = FREE, input = example) => {
  const problem = readProblem(input), { markers, errors } = fromResult(problem, result);
  return check(problem, markers, settings, { errors });
};

test("ví dụ 1 của đề hợp lệ, dài 184 mm, đủ 90 sản phẩm", () => {
  const report = judge(answer());
  assert.deepEqual(report.errors, []);
  assert.equal(report.rows[0].length, 184);
  assert.equal(report.products, 90);
  assert.equal(report.fabric, 184 * 30);
  // Định mức từng cỡ nhân số lượng phải cộng lại đúng tổng vải.
  assert.ok(Math.abs(report.bySize.S * 60 + report.bySize.M * 30 - report.fabric) < 1e-6);
  assert.deepEqual(toResult(readProblem(example), fromResult(readProblem(example), answer()).markers), answer());
});

test("chế độ chiều: 1 chiều loại góc 180°, mỗi bộ 1 chiều thì được", () => {
  assert.match(judge(answer(), { ...FREE, mode: "one" }).errors[0], /xoay 180°/);
  assert.ok(judge(answer(), { ...FREE, mode: "set" }).valid);
});

test("loại thiếu chi tiết, sai đơn hàng, vượt giới hạn, lật và sai hình", () => {
  const missing = answer();
  missing.placements.pop();
  assert.ok(judge(missing).errors.some((text) => text.startsWith("Cỡ M")));
  const layers = answer();
  layers.markers[0].spreads = [31];
  assert.equal(judge(layers).errors.length, 2);
  for (const limit of [{ maxLayers: 29 }, { maxSets: 2 }, { tableLength: 183 }]) assert.equal(judge(answer(), { ...FREE, ...limit }).errors.length, 1);
  const flipped = answer();
  flipped.placements[0].vertices = [[60, 0], [0, 0], [0, 80], [60, 80]];
  assert.ok(judge(flipped).errors.some((text) => text.includes("lật")));
  const twoPieces = { ...example, pieces: [{ ...example.pieces[0], quantity: 2 }, example.pieces[1]] };
  assert.ok(judge(answer(), FREE, twoPieces).errors.some((text) => text.includes("thiếu 1 R1")));
});

test("chồng nhau: chạm được, lệch 0,009 mm được, 0,02 mm thì không", () => {
  const problem = readProblem(example), first = piece(0, 0, 0);
  assert.equal(overlaps(problem, first, piece(0, 60, 0)), false);
  assert.equal(overlaps(problem, first, piece(0, 59.991, 0)), false);
  assert.equal(overlaps(problem, first, piece(0, 59.96, 0)), true);
  assert.equal(overlaps(problem, first, piece(0, 0, 0)), true);
});

test("chồng nhau: hình chữ thập không có đỉnh nào nằm trong nhau, và chi tiết nằm gọn trong hõm", () => {
  const problem = readProblem({ W: 1500, order: { S: 1 }, pieces: [
    { id: "NGANG", size: "S", quantity: 1, vertices: rectangle(300, 20) }, { id: "DOC", size: "S", quantity: 1, vertices: rectangle(20, 300) },
    { id: "U", size: "S", quantity: 1, vertices: [[0, 0], [100, 0], [100, 100], [80, 100], [80, 20], [20, 20], [20, 100], [0, 100]] },
    { id: "VUONG", size: "S", quantity: 1, vertices: rectangle(60, 80) }] });
  assert.equal(overlaps(problem, piece(0, 0, 100), piece(1, 100, 0)), true);
  assert.equal(overlaps(problem, piece(2, 0, 0), piece(3, 20, 20)), false);
  assert.equal(overlaps(problem, piece(2, 0, 0), piece(3, 20, 19)), true);
});

test("đầu vào hỏng bị từ chối", () => {
  for (const bad of [null, [], {}, { W: 1500, order: { S: 1 }, pieces: [] }, { ...example, order: { S: 1.5 } }, { ...example, order: { XL: 3 } }]) {
    assert.throws(() => readProblem(bad), Error);
  }
});

const folder = new URL("../data/", import.meta.url);

test("bàn cắt ngắn được tuân theo; bàn quá ngắn thì báo lỗi", () => {
  const problem = readProblem(JSON.parse(readFileSync(new URL("228.json", folder), "utf8")));
  for (const plan of solve(problem, { ...FREE, tableLength: 3500 })) assert.ok(plan.markers.every((marker) => markerLength(problem, marker.placed) <= 3500));
  assert.throws(() => solve(problem, { ...FREE, tableLength: 300 }), /bàn cắt/);
});

test("giác lại giữ nguyên chi tiết đã khóa và đủ bộ, kể cả chế độ mỗi bộ 1 chiều", () => {
  const problem = readProblem(JSON.parse(readFileSync(new URL("228.json", folder), "utf8")));
  const sets = setsFrom({ S: 1, M: 1 }), settings = { ...FREE, mode: "set" };
  const locked = nest(problem, sets, settings, []).slice(0, 2).map((item) => ({ ...item, x: item.x + 700.123, locked: true }));
  const placed = nest(problem, sets, settings, locked);
  for (const item of locked) assert.ok(placed.some((other) => other.locked && other.x === item.x && other.y === item.y && other.type === item.type));
  assert.deepEqual(check(problem, [{ id: 1, spreads: [1], sets, placed }], settings, { wholeOrder: false }).errors, []);
});
