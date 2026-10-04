import { Suspense } from "react";
import { MainChart } from "@/components/MainChart";
import { Skeleton } from "@/components/States";

export default function Home() {
  return (
    <Suspense fallback={<Skeleton label="Loading main chart" />}>
      <MainChart />
    </Suspense>
  );
}
