import { NextResponse, type NextRequest } from "next/server";
import { SESSION_COOKIE_NAME } from "@/lib/server/auth";

export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;

  if (
    pathname.startsWith("/account") ||
    pathname.startsWith("/chat") ||
    pathname.startsWith("/orders") ||
    pathname.startsWith("/saved")
  ) {
    const hasCookie = Boolean(
      request.cookies.get(SESSION_COOKIE_NAME)?.value?.trim()
    );
    if (!hasCookie) {
      const loginUrl = new URL("/login", request.url);
      loginUrl.searchParams.set("next", pathname);
      return NextResponse.redirect(loginUrl);
    }
  }

  return NextResponse.next();
}

export const config = {
  matcher: ["/account/:path*", "/chat/:path*", "/orders/:path*", "/saved/:path*"],
};
