import type { Job } from "../api/types";

/** What the job is doing or how it ended, in one line. */
export function headline(job: Job): string {
  const what = job.kind === "import" ? "Import der alten Preise" : "Sammlung";
  if (job.running) {
    const done = job.results.filter((result) => !["waiting", "running"].includes(result.status)).length;
    return job.kind === "import" ? `${what} läuft` : `${what} läuft: ${done} von ${job.results.length} Quellen fertig`;
  }
  if (job.error === "cancelled") {
    return `${what} abgebrochen`;
  }
  return job.error ? `${what} fehlgeschlagen` : `${what} fertig`;
}
