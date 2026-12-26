const fs = require("node:fs");
const logql = require("@grafana/lezer-logql").parser;
const promql = require("@prometheus-io/lezer-promql").parser;

function children(node) {
  const result = [];
  for (let child = node.firstChild; child; child = child.nextSibling) result.push(child);
  return result;
}

function inspect(kind, query) {
  const loki = kind === "loki";
  const tree = (loki ? logql : promql).parse(query);
  const source = (node) => query.slice(node.from, node.to);
  const selectors = [];
  const durations = [];

  function visit(node) {
    if (node.type.isError || ["StepInvariantExpr", "AnchoredExpr", "SmoothedExpr"].includes(node.name)) {
      throw new Error("Unsupported query expression");
    }
    if (node.name === (loki ? "Selector" : "VectorSelector")) {
      const parts = [];
      function matchers(part) {
        if (["Matcher", "QuotedLabelMatcher", "UnquotedLabelMatcher"].includes(part.name)) {
          const [label, op, value] = children(part);
          parts.push([source(label), source(op), source(value)]);
        } else if (!loki && ["Identifier", "QuotedLabelName"].includes(part.name)) {
          parts.push(["__name__", "=", part.name === "Identifier" ? JSON.stringify(source(part)) : source(part)]);
        } else {
          children(part).forEach(matchers);
        }
      }
      matchers(node);
      selectors.push(parts);
    }
    if (loki && node.name === "Duration") durations.push(source(node));
    if (!loki && ["DurationExpr", "OffsetDurationExpr"].includes(node.name) &&
        node.parent?.name !== "OffsetDurationExpr") durations.push(source(node));
    children(node).forEach(visit);
  }
  visit(tree.topNode);
  return {selectors, durations};
}

try {
  const {kind, query} = JSON.parse(fs.readFileSync(0, "utf8"));
  process.stdout.write(JSON.stringify(inspect(kind, query)));
} catch {
  process.exitCode = 1;
}
