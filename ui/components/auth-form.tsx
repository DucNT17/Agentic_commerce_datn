import Form from "next/form";

import { Input } from "./ui/input";
import { Label } from "./ui/label";

export function AuthForm({
  action,
  children,
  defaultEmail = "",
  showFullName = false,
}: {
  action: NonNullable<
    string | ((formData: FormData) => void | Promise<void>) | undefined
  >;
  children: React.ReactNode;
  defaultEmail?: string;
  showFullName?: boolean;
}) {
  return (
    <Form action={action} className="flex flex-col gap-5">
      {showFullName && (
        <div className="flex flex-col gap-2">
          <Label
            className="font-medium text-zinc-700 dark:text-zinc-300 text-sm"
            htmlFor="full_name"
          >
            Họ và tên
          </Label>

          <Input
            autoComplete="name"
            autoFocus
            className="bg-zinc-50 dark:bg-zinc-800 border-zinc-200 dark:border-zinc-700 text-zinc-900 dark:text-white placeholder:text-zinc-400 dark:placeholder:text-zinc-500 focus:border-zinc-400 dark:focus:border-zinc-500 focus:ring-zinc-200 dark:focus:ring-zinc-700 rounded-xl h-12 text-md"
            id="full_name"
            name="full_name"
            placeholder="Nguyễn Văn A"
            type="text"
          />
        </div>
      )}

      <div className="flex flex-col gap-2">
        <Label
          className="font-medium text-zinc-700 dark:text-zinc-300 text-sm"
          htmlFor="email"
        >
          Địa chỉ Email
        </Label>

        <Input
          autoComplete="email"
          autoFocus={!showFullName}
          className="bg-zinc-50 dark:bg-zinc-800 border-zinc-200 dark:border-zinc-700 text-zinc-900 dark:text-white placeholder:text-zinc-400 dark:placeholder:text-zinc-500 focus:border-zinc-400 dark:focus:border-zinc-500 focus:ring-zinc-200 dark:focus:ring-zinc-700 rounded-xl h-12 text-md"
          defaultValue={defaultEmail}
          id="email"
          name="email"
          placeholder="email@example.com"
          required
          type="email"
        />
      </div>

      <div className="flex flex-col gap-2">
        <Label
          className="font-medium text-zinc-700 dark:text-zinc-300 text-sm"
          htmlFor="password"
        >
          Mật khẩu
        </Label>

        <Input
          autoComplete={showFullName ? "new-password" : "current-password"}
          className="bg-zinc-50 dark:bg-zinc-800 border-zinc-200 dark:border-zinc-700 text-zinc-900 dark:text-white placeholder:text-zinc-400 dark:placeholder:text-zinc-500 focus:border-zinc-400 dark:focus:border-zinc-500 focus:ring-zinc-200 dark:focus:ring-zinc-700 rounded-xl h-12 text-md"
          id="password"
          name="password"
          placeholder="Nhập mật khẩu (tối thiểu 6 ký tự)…"
          required
          type="password"
          minLength={6}
        />
      </div>

      {children}
    </Form>
  );
}
