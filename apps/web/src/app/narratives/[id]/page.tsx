import { Suspense } from "react";
import { Skeleton } from "@/components/States";
import { StoryExplorer } from "@/components/StoryExplorer";

export default async function NarrativePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <Suspense fallback={<Skeleton rows={8} label="Loading narrative" />}>
      <StoryExplorer id={id} />
    </Suspense>
  );
}
