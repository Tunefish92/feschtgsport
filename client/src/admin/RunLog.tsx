import { urls } from "../api/client";
import { ErrorNote, Note } from "../components/Message";
import { count, duration, moment } from "../lib/format";
import { useApi } from "../lib/useApi";
import { Badge } from "./Badge";

/** The last runs of one source, or of all when `source` is empty. */
export function RunLog({ source }: { source: string }) {
  const { data, error, reload } = useApi(urls.runs(source));
  if (!data) {
    return error ? <ErrorNote error={error} retry={reload} /> : <div className="loading" aria-busy="true" />;
  }
  if (data.length === 0) {
    return <Note>Noch kein Lauf.</Note>;
  }
  return (
    <div className="scroll" tabIndex={0} role="region" aria-label="Protokoll">
      <table>
        <thead>
          <tr>
            <th scope="col">Start</th>
            {!source && <th scope="col">Quelle</th>}
            <th scope="col">Ergebnis</th>
            <th scope="col" className="number">
              Einträge
            </th>
            <th scope="col" className="number">
              Dauer
            </th>
            <th scope="col">Fehler</th>
          </tr>
        </thead>
        <tbody>
          {data.map((run) => (
            <tr key={run.id}>
              <td>{moment(run.started)}</td>
              {!source && <td>{run.source}</td>}
              <td>
                <Badge status={run.status} />
              </td>
              <td className="number">{run.records === null ? "" : count(run.records)}</td>
              <td className="number">{run.finished ? duration(run.started, run.finished) : ""}</td>
              <td className="run-error">{run.error}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
