import { compare } from "bcrypt-ts";
import NextAuth, { type DefaultSession } from "next-auth";
import type { DefaultJWT } from "next-auth/jwt";
import Credentials from "next-auth/providers/credentials";
import { authConfig } from "./auth.config";

export type UserType = "regular";

declare module "next-auth" {
  interface Session extends DefaultSession {
    user: {
      id: string;
      type: UserType;
      accessToken?: string;
    } & DefaultSession["user"];
  }

  interface User {
    id?: string;
    email?: string | null;
    name?: string | null;
    type: UserType;
    accessToken?: string;
  }
}

declare module "next-auth/jwt" {
  interface JWT extends DefaultJWT {
    id: string;
    type: UserType;
    accessToken?: string;
  }
}

const FASTAPI_URL = process.env.FASTAPI_URL || "http://127.0.0.1:8000";

export const {
  handlers: { GET, POST },
  auth,
  signIn,
  signOut,
} = NextAuth({
  ...authConfig,
  providers: [
    // Regular login - calls FastAPI
    Credentials({
      id: "credentials",
      credentials: {
        email: { label: "Email", type: "email" },
        password: { label: "Password", type: "password" },
      },
      async authorize({ email, password }: any) {
        // DEBUG: Log what NextAuth receives
        console.log("[DEBUG] NextAuth authorize - Email:", email);
        console.log("[DEBUG] NextAuth authorize - Password length:", password?.length);
        console.log("[DEBUG] NextAuth authorize - Password (first 3 chars):", password?.substring(0, 3) + "***");

        try {
          const response = await fetch(`${FASTAPI_URL}/api/auth/login`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email, password }),
          });

          if (!response.ok) {
            console.error("Login failed:", await response.text());
            return null;
          }

          const data = await response.json();

          return {
            id: data.user_id,
            email: email,
            name: data.full_name,
            type: "regular" as UserType,
            accessToken: data.access_token,
          };
        } catch (error) {
          console.error("Login error:", error);
          return null;
        }
      },
    }),
  ],
  callbacks: {
    jwt({ token, user }) {
      if (user) {
        token.id = user.id as string;
        token.name = user.name;
        token.type = user.type;
        if (user.accessToken) {
          token.accessToken = user.accessToken;
        }
      }
      return token;
    },
    session({ session, token }) {
      if (session.user) {
        session.user.id = token.id;
        session.user.name = token.name;
        session.user.type = token.type;
        if (token.accessToken) {
          session.user.accessToken = token.accessToken;
        }
      }
      return session;
    },
  },
});

