// useHydrated() → false while the page is plain HTML from the server, true
// once React has "hydrated" it (attached the click and typing handlers).
// Forms use it to stay disabled until then: typing or clicking earlier would
// be lost, because no React code is listening yet.
import { useSyncExternalStore } from "react";

// Nothing ever changes after hydration, so there is nothing to subscribe to.
const subscribe = () => () => {};

export function useHydrated(): boolean {
  // The 3rd argument is used on the server and during hydration (false);
  // the 2nd one right after hydration (true), which re-renders the component.
  return useSyncExternalStore(
    subscribe,
    () => true,
    () => false,
  );
}
