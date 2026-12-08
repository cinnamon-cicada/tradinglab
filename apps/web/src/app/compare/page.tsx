import { Suspense } from "react";
import { Compare } from "@/components/Compare";
import { Skeleton } from "@/components/States";

export default function ComparePage() {
  return (
    <Suspense fallback={<Skeleton label="Loading comparison" />}>
      <Compare />
    </Suspense>
  );
}
