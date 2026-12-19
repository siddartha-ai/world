import type { TimelineBucket } from "./api";

export const COVERAGE_LABEL: Record<TimelineBucket["coverage"], string> = {
  covered: "sources polled",
  partial: "sources polled for part of it",
  not_covered: "no source polled",
  unknown: "coverage unknown",
};
