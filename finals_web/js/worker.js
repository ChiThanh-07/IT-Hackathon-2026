// Chạy thuật toán ngoài luồng giao diện, để trang vẫn mượt và nút Dừng dừng được ngay.
import { check, readProblem } from "./plan.js";
import { nest, solve } from "./solver.js";

onmessage = ({ data: { task, input, settings, sets, locked } }) => {
  try {
    const problem = readProblem(input);
    if (task === "nest") return postMessage({ done: nest(problem, sets, settings, locked) });
    const plans = solve(problem, settings, (text) => postMessage({ progress: text }));
    postMessage({ progress: "Đang kiểm tra các phương án" });
    postMessage({ done: plans.map((plan) => ({ ...plan, report: check(problem, plan.markers, settings) })) });
  } catch (error) {
    postMessage({ error: error.message });
  }
};
