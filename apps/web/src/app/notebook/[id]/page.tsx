import { SnapshotView } from "@/components/SnapshotView";

export default async function SnapshotPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <SnapshotView id={id} />;
}
