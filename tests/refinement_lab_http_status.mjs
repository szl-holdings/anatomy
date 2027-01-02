/* Exercise the shipped refinement lab against mocked HTTP responses. */
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const source = fs.readFileSync(path.join(root, "refinement-lab.js"), "utf8");

function element(id) {
  return {
    id,
    textContent: "",
    className: "",
    hidden: false,
    value: "",
    children: [],
    addEventListener() {},
    append() {},
    replaceChildren(...nodes) { this.children = nodes; },
  };
}

function loadLab(fetchImpl) {
  const nodes = {};
  const document = {
    getElementById(id) {
      if (!nodes[id]) nodes[id] = element(id);
      return nodes[id];
    },
    createElement(tag) {
      return { tag, textContent: "", children: [], append(...kids) { this.children.push(...kids); } };
    },
  };
  const context = vm.createContext({
    document,
    fetch: fetchImpl,
    encodeURIComponent,
  });
  vm.runInContext(source, context, { filename: "refinement-lab.js" });
  return { nodes, document };
}

function jsonResponse(status, body) {
  return {
    ok: status >= 200 && status < 300,
    status,
    async json() { return body; },
  };
}

async function waitFor(predicate, label) {
  for (let i = 0; i < 40; i++) {
    if (predicate()) return;
    await new Promise((resolve) => setTimeout(resolve, 10));
  }
  throw new Error("timed out waiting for " + label);
}

async function main() {
  const report = {};

  {
    const lab = loadLab(async (url) => {
      if (String(url).includes("/status")) {
        return jsonResponse(503, { state: "MEASURED", ready: true, receipt_count: 9 });
      }
      return jsonResponse(200, { handles: [{ error_code: "SHOULD_NOT_RENDER", repair_attempts: 1 }] });
    });
    await waitFor(() => lab.nodes.state && lab.nodes.state.textContent.startsWith("UNAVAILABLE"), "status failure");
    report.statusFailure = lab.nodes.state.textContent;
    report.statusFailureCards = (lab.nodes.cards && lab.nodes.cards.children.length) || 0;
  }

  {
    const lab = loadLab(async (url) => {
      if (String(url).includes("/patterns")) return jsonResponse(502, { handles: [{ error_code: "LEAK" }] });
      return jsonResponse(200, { state: "REVIEW_REQUIRED", ready: true, receipt_count: 1, pattern_count: 1, source_revision: "abc", state_sha256: "def" });
    });
    await waitFor(() => lab.nodes.state && String(lab.nodes.state.textContent).includes("UNAVAILABLE"), "patterns failure");
    report.patternsFailure = lab.nodes.state.textContent;
    report.patternsFailureCards = (lab.nodes.cards && lab.nodes.cards.children.length) || 0;
  }

  {
    const lab = loadLab(async (url) => {
      if (String(url).includes("/patterns")) {
        return jsonResponse(200, { handles: [{ error_code: "FIXTURE_ERROR", repair_attempts: 2, verified_repair_rate: 0.5, regression_rate: 0, mean_audit_confidence: 0.8, model_pair_sha256: "a".repeat(64), id: "refinement:fixture" }] });
      }
      return jsonResponse(200, { state: "REVIEW_REQUIRED", ready: true, receipt_count: 3, pattern_count: 1, source_revision: "abc123", state_sha256: "def456" });
    });
    await waitFor(() => lab.nodes.state && lab.nodes.state.textContent.includes("REVIEW_REQUIRED"), "success");
    report.success = lab.nodes.state.textContent;
    report.successCards = lab.nodes.cards.children.length;
  }

  process.stdout.write(JSON.stringify(report));
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
