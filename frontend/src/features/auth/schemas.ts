import { z } from "zod";

export const email = z.string().trim().min(1, "Enter your email address.").pipe(z.email("Enter a valid email address."));
/** Mirrors the server policy; the server remains the authority. */
export const newPassword = z.string()
  .min(10, "Use at least 10 characters.")
  .max(128, "Use at most 128 characters.")
  .refine((v) => !/^\d+$/.test(v), "Use more than just numbers.");
export const otp = z.string().trim().regex(/^\d{6}$/, "Enter the 6 digit code.");
