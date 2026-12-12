"use client";

import { usePathname, useRouter } from "next/navigation";
import type { ButtonHTMLAttributes } from "react";

interface NavButtonProps extends Omit<ButtonHTMLAttributes<HTMLButtonElement>, "onClick"> {
  /** "/harta" sau "/#sec-program" */
  href: string;
}

/**
 * Buton de navigare: pe pagina principală derulează fluid la secțiune,
 * altfel navighează către rută (păstrând hash-ul pentru secțiuni).
 */
export default function NavButton({ href, children, type = "button", ...rest }: NavButtonProps) {
  const router = useRouter();
  const pathname = usePathname();

  const handleClick = () => {
    const [path, hash] = href.split("#");
    if (pathname === (path || "/") && hash) {
      document.getElementById(hash)?.scrollIntoView({ behavior: "smooth", block: "start" });
      try {
        history.replaceState(null, "", `#${hash}`);
      } catch {
        // restricții de istoric în medii sandbox
      }
      return;
    }
    router.push(href);
  };

  return (
    <button type={type} onClick={handleClick} {...rest}>
      {children}
    </button>
  );
}
