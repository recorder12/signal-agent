import { Log } from "@/components/Log";

export const metadata = { title: "Activity" };

export default function Page() {
  return <section className="lead"><h1>Activity</h1><p>Everything the agents did, newest first. Times are New York.</p><Log /></section>;
}
