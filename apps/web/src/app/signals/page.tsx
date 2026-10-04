import { Suspense } from "react";
import { SignalBoard } from "@/components/SignalBoard";
import { Skeleton } from "@/components/States";

export default function SignalsPage() {
  return (
    <Suspense fallback={<Skeleton label="Loading signals" />}>
      <SignalBoard />
    </Suspense>
  );
}
