import * as T from "@radix-ui/react-tooltip";
import type { ReactNode } from "react";

/** Small tooltip; works on hover and keyboard focus. The trigger must be focusable (a button or tabIndex=0). */
export function Tooltip({ content, children, side = "top" }: { content: ReactNode; children: ReactNode; side?: "top" | "right" | "bottom" | "left" }) {
  return (
    <T.Provider delayDuration={200}>
      <T.Root>
        <T.Trigger asChild>{children}</T.Trigger>
        <T.Portal>
          <T.Content side={side} sideOffset={6} className="z-50 max-w-xs rounded-md bg-nacht px-2.5 py-1.5 text-xs font-medium leading-5 text-white shadow-lg">
            {content}
            <T.Arrow className="fill-nacht" />
          </T.Content>
        </T.Portal>
      </T.Root>
    </T.Provider>
  );
}
