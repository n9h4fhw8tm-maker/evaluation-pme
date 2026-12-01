import { useEffect, useState } from "react";

/** Mascotte décorative en bas à droite de l'écran : un clic la fait cancaner. */
export function Canard() {
  const [coin, setCoin] = useState(false);
  useEffect(() => {
    if (!coin) return;
    const t = setTimeout(() => setCoin(false), 1200);
    return () => clearTimeout(t);
  }, [coin]);
  return (
    <div className="fixed right-4 bottom-4 z-40 print:hidden">
      {coin && (
        <span
          role="status"
          className="absolute right-12 bottom-14 rounded-md border border-bordure bg-white px-2 py-1 text-xs font-medium whitespace-nowrap text-primaire shadow-sm"
        >
          Coin coin !
        </span>
      )}
      <button
        type="button"
        aria-label="Canard"
        title="Coin !"
        onClick={() => setCoin(true)}
        className={`canard block rounded-full p-1 opacity-90 transition-opacity hover:opacity-100 focus-visible:outline-2 focus-visible:outline-primaire ${coin ? "canard-dandine" : ""}`}
      >
        <svg
          width="56"
          height="50"
          viewBox="0 0 64 56"
          aria-hidden="true"
          focusable="false"
        >
          {/* ombre */}
          <ellipse cx="32" cy="52" rx="20" ry="3" fill="#14526C" opacity="0.15" />
          {/* corps */}
          <path
            d="M8 30c0-6 6-9 12-8 4 1 7 3 11 3h8c9 0 17 6 17 14 0 8-9 11-24 11S8 46 8 38c0-3 1-6 0-8z"
            fill="#FFD43B"
            stroke="#E0A800"
            strokeWidth="1.5"
          />
          {/* aile */}
          <path
            d="M26 34c6-2 14-1 17 3-3 5-12 6-18 3-2-1-2-5 1-6z"
            fill="#FFC20E"
            stroke="#E0A800"
            strokeWidth="1.2"
          />
          {/* tête */}
          <circle cx="44" cy="18" r="11" fill="#FFD43B" stroke="#E0A800" strokeWidth="1.5" />
          {/* bec */}
          <path
            d="M53 18c4-1 8 0 9 2-1 3-6 4-10 3z"
            fill="#F47230"
            stroke="#C9531A"
            strokeWidth="1"
          />
          {/* œil */}
          <circle cx="47" cy="15" r="2.2" fill="#14526C" />
          <circle cx="47.7" cy="14.3" r="0.7" fill="#fff" />
        </svg>
      </button>
    </div>
  );
}
