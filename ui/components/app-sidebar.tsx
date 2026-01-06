"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import type { User } from "next-auth";
import { PlusIcon } from "@/components/icons";
import {
  SidebarHistory,
} from "@/components/sidebar-history";
import { SidebarUserNav } from "@/components/sidebar-user-nav";
import { Button } from "@/components/ui/button";
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarHeader,
  SidebarMenu,
  useSidebar,
} from "@/components/ui/sidebar";
import { Tooltip, TooltipContent, TooltipTrigger } from "./ui/tooltip";

export function AppSidebar({ user }: { user: User | undefined }) {
  const router = useRouter();
  const { setOpenMobile } = useSidebar();

  return (
    <Sidebar className="group-data-[side=left]:border-r border-zinc-200 dark:border-zinc-800">
      <SidebarHeader className="border-b border-zinc-200 dark:border-zinc-800 pb-4">
        <SidebarMenu>
          <div className="flex flex-col gap-2">
            <Link
              className="flex flex-row items-center gap-3"
              href="/"
              onClick={() => {
                setOpenMobile(false);
              }}
            >
              {/* Logo */}
              <div className="bg-zinc-900 dark:bg-white p-2 rounded-lg flex-shrink-0">
                <svg
                  xmlns="http://www.w3.org/2000/svg"
                  width="20"
                  height="20"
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
              <div className="flex flex-col">
                <span className="font-bold text-sm text-zinc-900 dark:text-white leading-tight">
                  Agentic Ecommerce
                </span>
                <span className="text-xs text-zinc-500 dark:text-zinc-400">
                  Chatbot
                </span>
              </div>
            </Link>

            <Tooltip>
              <TooltipTrigger asChild>
                <Button
                  className="w-full h-9 gap-2 bg-zinc-900 dark:bg-white text-white dark:text-zinc-900 hover:bg-zinc-800 dark:hover:bg-zinc-100 mt-2"
                  onClick={() => {
                    setOpenMobile(false);
                    router.push("/");
                    router.refresh();
                  }}
                  type="button"
                >
                  <PlusIcon />
                  <span className="text-sm">Cuộc trò chuyện mới</span>
                </Button>
              </TooltipTrigger>
              <TooltipContent align="end" className="hidden md:block">
                Tạo cuộc trò chuyện mới
              </TooltipContent>
            </Tooltip>
          </div>
        </SidebarMenu>
      </SidebarHeader>

      <SidebarContent className="px-2">
        <div className="py-2">
          <p className="px-2 text-xs font-medium text-zinc-500 dark:text-zinc-400 uppercase tracking-wider mb-2">
            Lịch sử trò chuyện
          </p>
        </div>
        <SidebarHistory user={user} />
      </SidebarContent>

      <SidebarFooter className="border-t border-zinc-200 dark:border-zinc-800 p-2">
        {user && <SidebarUserNav user={user} />}
      </SidebarFooter>
    </Sidebar>
  );
}
