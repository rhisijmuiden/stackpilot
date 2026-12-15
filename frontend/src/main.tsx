import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";
import { Toaster } from "sonner";
import App from "./App";
import "./i18n";
import "./index.css";
import { applyDensity, AuthProvider, localStorageGet } from "./lib/auth";
import { CustomerProvider } from "./components/customers";
import { StepUpProvider } from "./components/security/StepUpProvider";

applyDensity(localStorageGet("mmn-density") || "compact");

const qc = new QueryClient({
  defaultOptions: { queries: { retry: 1, staleTime: 15_000, refetchOnWindowFocus: false } },
});

// The router base is the <base href> path, so the app works under a sub-path such as /mmn/.
const basename = new URL(document.baseURI).pathname.replace(/\/$/, "") || "/";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={qc}>
      <BrowserRouter basename={basename}>
        <AuthProvider>
          <CustomerProvider>
            <StepUpProvider>
              <App />
            </StepUpProvider>
            <Toaster position="bottom-right" richColors closeButton />
          </CustomerProvider>
        </AuthProvider>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
