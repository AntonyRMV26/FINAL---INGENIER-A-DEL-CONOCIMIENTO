import { useEffect, useRef, useState, FormEvent } from "react";
import { ArrowLeft, CheckCircle2, Send, ImagePlus, MapPin } from "lucide-react";
import { api, errorDe, Punto } from "./datos";
import Mapa from "./Mapa";
import NotaVoz from "./NotaVoz";

type Acuse = { id: string; numero?: number; acuse: string; conVoz?: boolean };
export default function Reporte({ operador }: { operador: boolean }) {
  const [punto, marcar] = useState<Punto>(),
    [foto, imagen] = useState<File>();
  const [audio, voz] = useState<File>();
  const [grabando, bloquear] = useState(false);
  const [vozEstado, resultadoVoz] = useState("");
  const [recibo, guardar] = useState<Acuse | undefined>(() =>
    JSON.parse(sessionStorage.getItem("sira-acuse") || "null"),
  );
  const [nota, cambiarNota] = useState("");
  const [enviado, anotado] = useState(false);
  const notaId = useRef(crypto.randomUUID());
  const [estado, cambiar] = useState("RECIBIDO"),
    [err, error] = useState(""),
    [ocupado, enviando] = useState(false);
  const clave = useRef(crypto.randomUUID());
  useEffect(() => {
    if (!recibo) return;
    let cancelado = false,
      t: number;
    async function leer() {
      try {
        const r = await api<{
          estado: string;
          modalidades: Record<string, string>;
        }>("/reportes/" + recibo!.id, {
          headers: { "X-Acuse": recibo!.acuse },
        });
        if (cancelado) return;
        cambiar(r.estado);
        resultadoVoz(r.modalidades.audio || "");
        error("");
        if (["RECIBIDO", "PROCESANDO"].includes(r.estado))
          t = window.setTimeout(leer, 2000);
      } catch (e) {
        if (!cancelado) {
          error(errorDe(e));
          t = window.setTimeout(leer, 6000);
        }
      }
    }
    leer();
    return () => {
      cancelado = true;
      clearTimeout(t);
    };
  }, [recibo]);
  async function enviar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const campos = new FormData(e.currentTarget),
      body = new FormData();
    if (grabando || ocupado) return;
    if (!foto && !audio && !String(campos.get("texto")).trim()) {
      error("Escribe un mensaje, adjunta una foto o envía una nota de voz.");
      return;
    }
    if (foto && foto.size > 8388608) {
      error("Elige una imagen de hasta 8 MiB.");
      return;
    }
    if (foto) body.append("foto", foto);
    if (audio) body.append("audio", audio);
    body.append(
      "meta",
      JSON.stringify({
        texto: campos.get("texto"),
        referencia: campos.get("referencia"),
        lat: punto?.[0],
        lon: punto?.[1],
      }),
    );
    enviando(true);
    error("");
    try {
      const r = await api<Acuse>("/reportes", {
        method: "POST",
        headers: { "Idempotency-Key": clave.current },
        body,
      });
      r.conVoz = !!audio;
      sessionStorage.setItem("sira-acuse", JSON.stringify(r));
      guardar(r);
    } catch (e) {
      error(errorDe(e));
    } finally {
      enviando(false);
    }
  }
  function limpiar() {
    anotado(false);
    cambiarNota("");
    notaId.current = crypto.randomUUID();
    sessionStorage.removeItem("sira-acuse");
    guardar(undefined);
    marcar(undefined);
    imagen(undefined);
    voz(undefined);
    resultadoVoz("");
    error("");
    cambiar("RECIBIDO");
    clave.current = crypto.randomUUID();
  }
  return (
    <main className="reporte">
      {operador && (
        <a className="link" href="/">
          <ArrowLeft />
          Volver al panel
        </a>
      )}
      {recibo ? (
        <section className="caja p-7 grid gap-5">
          <CheckCircle2 className="check" />
          <h1>
            Reporte recibido
            {recibo.numero && " · I-" + String(recibo.numero).padStart(3, "0")}
          </h1>
          <p>
            Conserva esta pestaña para consultar el estado o añadir una
            aclaración.
          </p>
          <code>{recibo.id}</code>
          <div className="par" aria-live="polite">
            Estado del análisis <b>{estado}</b>
          </div>
          {recibo.conVoz && vozEstado && (
            <p className="nota">
              {vozEstado === "OK"
                ? "Nota de voz transcrita."
                : vozEstado === "SIN_DATOS"
                  ? "No se detectó voz. Envía otra grabación o un mensaje escrito."
                  : "El operador deberá revisar la nota de voz."}
            </p>
          )}
          {estado === "PROCESANDO" && recibo.conVoz && (
            <p>Estamos analizando la grabación. Puede tardar unos segundos.</p>
          )}
          <p>El envío pertenece a una simulación y no moviliza ayuda.</p>
          {["LISTO", "PARCIAL"].includes(estado) && !enviado && (
            <form
              className="grid gap-3"
              onSubmit={async (e) => {
                e.preventDefault();
                try {
                  await api("/reportes/" + recibo.id + "/aclaraciones", {
                    method: "POST",
                    headers: {
                      "Content-Type": "application/json",
                      "X-Acuse": recibo.acuse,
                    },
                    body: JSON.stringify({ texto: nota, id: notaId.current }),
                  });
                  anotado(true);
                  error("");
                } catch (e) {
                  error(errorDe(e));
                }
              }}
            >
              <label>
                Aclaración opcional
                <textarea
                  minLength={3}
                  maxLength={600}
                  required
                  value={nota}
                  onChange={(e) => cambiarNota(e.target.value)}
                  placeholder="¿Cambió algo desde el envío?"
                />
              </label>
              <button className="sec">Añadir aclaración</button>
            </form>
          )}
          {enviado && <strong>El operador recibió la aclaración.</strong>}
          <button onClick={limpiar} className="principal">
            Crear otro reporte
          </button>
        </section>
      ) : (
        <form
          className="caja grid gap-5 p-6"
          onSubmit={enviar}
          onChange={() => {
            clave.current = crypto.randomUUID();
          }}
        >
          <div>
            <h1>Nuevo reporte</h1>
            <p>
              Simulación en Huancayo. Envía texto, voz o una foto. Usa datos
              ficticios y evita identificar a personas. Este canal no moviliza
              ayuda.
            </p>
          </div>
          <label>
            ¿Qué ocurrió?
            <textarea
              maxLength={4000}
              name="texto"
              rows={4}
              placeholder="Describe lo que ves y la ayuda que hace falta."
            />
          </label>
          <NotaVoz
            archivo={audio}
            cambiar={(a) => {
              voz(a);
              clave.current = crypto.randomUUID();
            }}
            bloquear={bloquear}
          />
          <label className="adjunto">
            <ImagePlus />
            {foto ? foto.name : "Adjuntar una fotografía"}
            <small>JPEG o PNG · Hasta 8 MiB</small>
            <input
              type="file"
              accept="image/jpeg,image/png"
              onChange={(e) => imagen(e.target.files?.[0])}
            />
          </label>
          {foto && (
            <button
              type="button"
              className="link"
              onClick={() => {
                imagen(undefined);
                clave.current = crypto.randomUUID();
              }}
            >
              Quitar fotografía
            </button>
          )}
          <label>
            Referencia de ubicación <small>Opcional</small>
            <input
              name="referencia"
              maxLength={160}
              placeholder="Barrio, calle o lugar cercano"
            />
          </label>
          <div>
            <div className="par mb-2">
              <b className="flex gap-2">
                <MapPin />
                {punto ? punto.join(", ") : "Marca un punto si lo conoces"}
              </b>
              {punto && (
                <button
                  type="button"
                  className="link"
                  onClick={() => {
                    marcar(undefined);
                    clave.current = crypto.randomUUID();
                  }}
                >
                  Quitar
                </button>
              )}
            </div>
            <Mapa
              punto={punto}
              marcar={(p) => {
                marcar(p);
                clave.current = crypto.randomUUID();
              }}
            />
          </div>
          <p className="nota">
            El equipo de la simulación podrá revisar lo que envíes. Se guardan
            el mensaje, la grabación, la foto y la ubicación que incluyas.
          </p>
          <button className="principal" disabled={ocupado || grabando}>
            <Send />
            {ocupado ? "Enviando…" : "Enviar reporte"}
          </button>
        </form>
      )}
      {err && (
        <div className="mt-3" role="alert">
          {err}
        </div>
      )}
    </main>
  );
}
