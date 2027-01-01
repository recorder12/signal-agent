import NextLink from "next/link";
import type { ComponentProps } from "react";
import { to } from "@/lib/base";

/** Every link inside Signal Agent goes through here, so that it stays under /agents. */
export default function Link({ href, ...rest }: Omit<ComponentProps<typeof NextLink>, "href"> & { href: string }) {
  return <NextLink href={to(href)} {...rest} />;
}
