"use server";

import { z } from "zod";
import { signIn } from "./auth";

const FASTAPI_URL = process.env.FASTAPI_URL || "http://127.0.0.1:8000";

const authFormSchema = z.object({
  email: z.string().email(),
  password: z.string().min(6),
});

export type LoginActionState = {
  status: "idle" | "in_progress" | "success" | "failed" | "invalid_data";
};

export const login = async (
  _: LoginActionState,
  formData: FormData
): Promise<LoginActionState> => {
  try {
    const validatedData = authFormSchema.parse({
      email: formData.get("email"),
      password: formData.get("password"),
    });

    // DEBUG: Log the password being sent for login
    console.log("[DEBUG] Login - Email:", validatedData.email);
    console.log("[DEBUG] Login - Password length:", validatedData.password.length);
    console.log("[DEBUG] Login - Password (first 3 chars):", validatedData.password.substring(0, 3) + "***");

    await signIn("credentials", {
      email: validatedData.email,
      password: validatedData.password,
      redirect: false,
    });

    return { status: "success" };
  } catch (error) {
    if (error instanceof z.ZodError) {
      return { status: "invalid_data" };
    }

    return { status: "failed" };
  }
};

const registerFormSchema = z.object({
  email: z.string().email(),
  password: z.string().min(6),
  full_name: z.string().min(2).optional(),
});

export type RegisterActionState = {
  status:
  | "idle"
  | "in_progress"
  | "success"
  | "failed"
  | "user_exists"
  | "invalid_data";
};

export const register = async (
  _: RegisterActionState,
  formData: FormData
): Promise<RegisterActionState> => {
  try {
    const validatedData = registerFormSchema.parse({
      email: formData.get("email"),
      password: formData.get("password"),
      full_name: formData.get("full_name") || undefined,
    });

    // DEBUG: Log the password being sent (remove in production!)
    console.log("[DEBUG] Register - Email:", validatedData.email);
    console.log("[DEBUG] Register - Full Name:", validatedData.full_name);
    console.log("[DEBUG] Register - Password length:", validatedData.password.length);

    // Register via FastAPI
    const registerResponse = await fetch(`${FASTAPI_URL}/api/auth/register`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        email: validatedData.email,
        password: validatedData.password,
        full_name: validatedData.full_name,
      }),
    });

    if (!registerResponse.ok) {
      const errorData = await registerResponse.json().catch(() => ({}));
      if (
        registerResponse.status === 400 &&
        errorData.detail?.includes("đã được sử dụng")
      ) {
        return { status: "user_exists" };
      }
      return { status: "failed" };
    }

    // Login after successful registration
    await signIn("credentials", {
      email: validatedData.email,
      password: validatedData.password,
      redirect: false,
    });

    return { status: "success" };
  } catch (error) {
    if (error instanceof z.ZodError) {
      return { status: "invalid_data" };
    }

    return { status: "failed" };
  }
};

