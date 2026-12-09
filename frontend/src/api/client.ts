/** Client HTTP minimal vers l'API FastAPI (proxy Vite : /api → 127.0.0.1:8000). */

export class ErreurApi extends Error {
  constructor(
    public readonly statut: number,
    message: string,
  ) {
    super(message);
  }
}

async function requete<T>(chemin: string, init?: RequestInit): Promise<T> {
  const estFormulaire = init?.body instanceof FormData;
  const reponse = await fetch(`/api${chemin}`, {
    ...init,
    headers: estFormulaire
      ? init?.headers
      : { "Content-Type": "application/json", ...init?.headers },
  });
  if (!reponse.ok) {
    let detail = reponse.statusText;
    try {
      const corps = (await reponse.json()) as { detail?: unknown };
      detail =
        typeof corps.detail === "string"
          ? corps.detail
          : JSON.stringify(corps.detail);
    } catch {
      /* corps non JSON */
    }
    throw new ErreurApi(reponse.status, detail);
  }
  return reponse.status === 204
    ? (undefined as T)
    : ((await reponse.json()) as T);
}

export const api = {
  get: <T>(chemin: string) => requete<T>(chemin),
  post: <T>(chemin: string, corps?: unknown) =>
    requete<T>(chemin, {
      method: "POST",
      body: corps === undefined ? undefined : JSON.stringify(corps),
    }),
  put: <T>(chemin: string, corps: unknown) =>
    requete<T>(chemin, { method: "PUT", body: JSON.stringify(corps) }),
  patch: <T>(chemin: string, corps: unknown) =>
    requete<T>(chemin, { method: "PATCH", body: JSON.stringify(corps) }),
  delete: <T = void>(chemin: string) =>
    requete<T>(chemin, { method: "DELETE" }),
  envoyer: <T>(chemin: string, formulaire: FormData) =>
    requete<T>(chemin, { method: "POST", body: formulaire }),
};
