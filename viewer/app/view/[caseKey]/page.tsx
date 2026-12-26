import { notFound } from "next/navigation";
import ViewerShell from "@/components/ViewerShell";
import { getViewerData } from "@/lib/queries";

export const dynamic = "force-dynamic";

type PageProps = {
  params: Promise<{ caseKey: string }>;
};

export async function generateMetadata({ params }: PageProps) {
  const { caseKey } = await params;
  const decoded = decodeURIComponent(caseKey);
  return {
    title: `${decoded}｜3D 自主賞屋`,
  };
}

export default async function ViewPage({ params }: PageProps) {
  const { caseKey } = await params;
  const decoded = decodeURIComponent(caseKey);

  if (!decoded.trim()) notFound();

  const data = await getViewerData(decoded);

  return <ViewerShell data={data} />;
}
