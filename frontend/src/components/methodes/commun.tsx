import type { ReactNode } from "react";
import { Input } from "@/components/ui/input";

export function ChampNombre({
  libelle,
  valeur,
  onChange,
  suffixe,
  className,
  desactive,
}: {
  libelle: string;
  valeur: string;
  onChange: (v: string) => void;
  suffixe?: string;
  className?: string;
  desactive?: boolean;
}) {
  return (
    <span className={className ?? "relative block"}>
      <Input
        aria-label={libelle}
        className="chiffres h-8 pr-6 text-right text-xs"
        disabled={desactive}
        value={valeur}
        onChange={(e) => onChange(e.target.value)}
      />
      {suffixe && (
        <span className="pointer-events-none absolute top-1.5 right-2 text-xs text-attenue">
          {suffixe}
        </span>
      )}
    </span>
  );
}

export function Option({
  children,
  ...props
}: { children: ReactNode } & React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <label className="flex items-center gap-2 text-sm">
      <input type="checkbox" {...props} />
      {children}
    </label>
  );
}
