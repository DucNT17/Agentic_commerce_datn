"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useSession } from "next-auth/react";
import { useActionState, useEffect, useState } from "react";

import { AuthForm } from "@/components/auth-form";
import { SubmitButton } from "@/components/submit-button";
import { toast } from "@/components/toast";
import { type LoginActionState, login } from "../actions";

export default function Page() {
  const router = useRouter();

  const [email, setEmail] = useState("");
  const [isSuccessful, setIsSuccessful] = useState(false);

  const [state, formAction] = useActionState<LoginActionState, FormData>(
    login,
    {
      status: "idle",
    }
  );

  const { update: updateSession } = useSession();

  // biome-ignore lint/correctness/useExhaustiveDependencies: router and updateSession are stable refs
  useEffect(() => {
    if (state.status === "failed") {
      toast({
        type: "error",
        description: "Email hoặc mật khẩu không đúng!",
      });
    } else if (state.status === "invalid_data") {
      toast({
        type: "error",
        description: "Dữ liệu không hợp lệ!",
      });
    } else if (state.status === "success") {
      setIsSuccessful(true);
      updateSession();
      router.refresh();
    }
  }, [state.status]);

  const handleSubmit = (formData: FormData) => {
    setEmail(formData.get("email") as string);
    formAction(formData);
  };

  return (
    <div className="flex min-h-dvh w-screen items-center justify-center bg-white dark:bg-zinc-950">
      <div className="w-full max-w-md mx-4">
        {/* Main Card */}
        <div className="bg-white dark:bg-zinc-900 border border-zinc-200 dark:border-zinc-800 rounded-2xl p-8 shadow-sm">
          {/* Logo & Header */}
          <div className="flex flex-col items-center justify-center gap-4 mb-8">
            {/* Robot Icon */}
            <div className="bg-zinc-900 dark:bg-white p-4 rounded-2xl">
              <svg
                xmlns="http://www.w3.org/2000/svg"
                width="32"
                height="32"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
                className="text-white dark:text-zinc-900"
              >
                <rect width="18" height="10" x="3" y="11" rx="2" />
                <circle cx="12" cy="5" r="2" />
                <path d="M12 7v4" />
                <line x1="8" x2="8" y1="16" y2="16" />
                <line x1="16" x2="16" y1="16" y2="16" />
              </svg>
            </div>

            <div className="text-center">
              <h1 className="text-2xl font-bold text-zinc-900 dark:text-white">
                Agentic Ecommerce Chatbot
              </h1>
              <p className="text-zinc-500 dark:text-zinc-400 text-sm mt-1">
                Trợ lý AI thông minh cho sản phẩm điện tử
              </p>
            </div>
          </div>

          {/* Login Title */}
          <div className="text-center mb-6">
            <h2 className="text-xl font-semibold text-zinc-900 dark:text-white">Đăng Nhập</h2>
            <p className="text-zinc-500 dark:text-zinc-400 text-sm mt-1">
              Nhập thông tin để truy cập hệ thống
            </p>
          </div>

          {/* Auth Form */}
          <AuthForm action={handleSubmit} defaultEmail={email}>
            <SubmitButton isSuccessful={isSuccessful}>
              <span className="flex items-center justify-center gap-2">
                <svg
                  xmlns="http://www.w3.org/2000/svg"
                  width="18"
                  height="18"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  <path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4" />
                  <polyline points="10 17 15 12 10 7" />
                  <line x1="15" x2="3" y1="12" y2="12" />
                </svg>
                Đăng Nhập
              </span>
            </SubmitButton>

            <p className="mt-6 text-center text-zinc-500 dark:text-zinc-400 text-sm">
              Chưa có tài khoản?{" "}
              <Link
                className="font-semibold text-zinc-900 dark:text-white hover:underline"
                href="/register"
              >
                Đăng ký miễn phí
              </Link>
            </p>
          </AuthForm>

          {/* Features hint */}
          <div className="mt-8 pt-6 border-t border-zinc-200 dark:border-zinc-800">
            <div className="flex items-center justify-center gap-6 text-zinc-400 dark:text-zinc-500 text-xs">
              <div className="flex items-center gap-1">
                <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10" />
                </svg>
                Bảo mật
              </div>
              <div className="flex items-center gap-1">
                <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M13 2 3 14h9l-1 8 10-12h-9l1-8z" />
                </svg>
                Nhanh chóng
              </div>
              <div className="flex items-center gap-1">
                <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <circle cx="12" cy="12" r="10" />
                  <path d="m9 12 2 2 4-4" />
                </svg>
                Chính xác
              </div>
            </div>
          </div>
        </div>

        {/* Footer */}
        <p className="text-center text-zinc-400 dark:text-zinc-500 text-xs mt-6">
          © 2026 Agentic Ecommerce Chatbot
        </p>
      </div>
    </div>
  );
}
