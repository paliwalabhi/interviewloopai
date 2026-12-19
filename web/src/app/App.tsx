import { useEffect, useState } from "react";

import type { ApiClient } from "../api/client";
import { ReplayPage } from "../replay/ReplayPage";
import { seqFrom } from "../replay/state";
import { ProblemPicker } from "./ProblemPicker";
import { SessionPage } from "./SessionPage";
import { sessionIdFrom, withSessionId } from "./url";

export function App({ client }: { client: ApiClient }) {
  const [sessionId, setSessionId] = useState(() => sessionIdFrom(window.location.search));
  const [seq, setSeq] = useState(() => seqFrom(window.location.search));

  useEffect(() => {
    const onPop = (): void => {
      setSessionId(sessionIdFrom(window.location.search));
      setSeq(seqFrom(window.location.search));
    };
    window.addEventListener("popstate", onPop);
    return () => {
      window.removeEventListener("popstate", onPop);
    };
  }, []);

  if (sessionId === null) {
    return (
      <ProblemPicker
        client={client}
        onStarted={(id) => {
          window.history.pushState(null, "", withSessionId(window.location.href, id));
          setSessionId(id);
        }}
      />
    );
  }
  // A seq in the address opens the replay at that event.
  if (seq !== null)
    return <ReplayPage key={sessionId} client={client} sessionId={sessionId} seq={seq} />;
  return <SessionPage key={sessionId} client={client} sessionId={sessionId} />;
}
