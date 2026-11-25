import { EventsClient } from "@/components/atlas/ClientViews";
import { eventData } from "@/lib/gold/atlas";

export const dynamic = "force-dynamic";

export default async function Page() {
  return <EventsClient events={await eventData()} />;
}
