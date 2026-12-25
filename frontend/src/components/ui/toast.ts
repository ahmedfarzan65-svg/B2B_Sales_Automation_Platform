import { create } from "zustand";

export interface ToastMessage {
  id: number;
  tone: "success" | "danger" | "neutral";
  title: string;
  description?: string;
}

interface ToastState {
  items: ToastMessage[];
  dismiss: (id: number) => void;
}

export const useToasts = create<ToastState>((set) => ({
  items: [],
  dismiss: (id) => set((s) => ({ items: s.items.filter((t) => t.id !== id) })),
}));

let next = 1;
const push = (tone: ToastMessage["tone"], title: string, description?: string) =>
  useToasts.setState((s) => ({ items: [...s.items.slice(-3), { id: next++, tone, title, description }] }));

export const toast = {
  success: (title: string, description?: string) => push("success", title, description),
  error: (title: string, description?: string) => push("danger", title, description),
  info: (title: string, description?: string) => push("neutral", title, description),
};
