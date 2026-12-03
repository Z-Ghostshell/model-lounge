import { useEffect, useState } from "react";
import { hasAdminKey } from "../lib/adminKey";

export function useAdminKeyReady(): boolean {
  const [ready, setReady] = useState(hasAdminKey());

  useEffect(() => {
    const sync = () => setReady(hasAdminKey());
    sync();
    window.addEventListener("model-lounge-admin-key-changed", sync);
    return () =>
      window.removeEventListener("model-lounge-admin-key-changed", sync);
  }, []);

  return ready;
}
