import "./styles.css";

import { QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { RouterProvider } from "react-router/dom";

import { AppTheme } from "@/app/AppTheme";
import { createRouter } from "@/app/router";
import { Toaster } from "@/components/ui/Toaster";
import { createQueryClient } from "@/lib/queryClient";

const queryClient = createQueryClient();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <AppTheme>
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={createRouter()} />
        <Toaster />
      </QueryClientProvider>
    </AppTheme>
  </StrictMode>,
);
