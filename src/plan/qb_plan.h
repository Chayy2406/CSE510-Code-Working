#pragma once

#include "plan/plan_node.h"

namespace qe {

// Pushdown modes:
//   "off"   - no predicates pushed to scans; everything filtered in one post-join Select.
//   "left"  - push only the Sailors-side predicates (S.rating, S.age) to S's scan.
//   "right" - push only the Reserves/Boats-side predicates (R.day, B.color) to R's/B's scans.
//   "both"  - push all predicates to their respective scans (alias of the old pushdown=on).
inline std::unique_ptr<PlanNode> BuildQBPlan(const std::string& join_order,
                                             const std::string& method1,
                                             const std::string& method2,
                                             const std::string& pushdown,
                                             std::int32_t rmin, std::int32_t amax,
                                             std::int32_t color, std::int32_t d1,
                                             std::int32_t d2) {
  bool push_left = (pushdown == "left" || pushdown == "both");
  bool push_right = (pushdown == "right" || pushdown == "both");

  std::vector<NamedPredicate> s_preds = {{"S.rating", CompareOp::kGt, rmin},
                                          {"S.age", CompareOp::kLt, amax}};
  std::vector<NamedPredicate> r_preds = {{"R.day", CompareOp::kGe, d1},
                                          {"R.day", CompareOp::kLe, d2}};
  std::vector<NamedPredicate> b_preds = {{"B.color", CompareOp::kEq, color}};

  auto make_leaf = [&](const std::string& table, std::vector<NamedPredicate> preds, bool push) {
    auto scan = PlanNode::Scan(table);
    if (push) return PlanNode::Select(std::move(scan), std::move(preds));
    return scan;
  };

  auto s_leaf = make_leaf("S", s_preds, push_left);
  auto r_leaf = make_leaf("R", r_preds, push_right);
  auto b_leaf = make_leaf("B", b_preds, push_right);

  std::unique_ptr<PlanNode> top;
  if (join_order == "order1") {
    auto join1 = PlanNode::Join(method1, std::move(r_leaf), "R.sid", std::move(s_leaf), "S.sid");
    top = PlanNode::Join(method2, std::move(join1), "R.bid", std::move(b_leaf), "B.bid");
  } else {
    auto join1 = PlanNode::Join(method1, std::move(r_leaf), "R.bid", std::move(b_leaf), "B.bid");
    top = PlanNode::Join(method2, std::move(join1), "R.sid", std::move(s_leaf), "S.sid");
  }

  std::vector<NamedPredicate> remaining_preds;
  if (!push_left) {
    remaining_preds.insert(remaining_preds.end(), s_preds.begin(), s_preds.end());
  }
  if (!push_right) {
    remaining_preds.insert(remaining_preds.end(), r_preds.begin(), r_preds.end());
    remaining_preds.insert(remaining_preds.end(), b_preds.begin(), b_preds.end());
  }
  if (!remaining_preds.empty()) {
    top = PlanNode::Select(std::move(top), std::move(remaining_preds));
  }
  return top;
}

}
