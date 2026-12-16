import { useEffect, useRef, useState } from "react";
import { AudioLines, Mic, Square, Trash2, Upload } from "lucide-react";

export default function NotaVoz({
  archivo,
  cambiar,
  bloquear,
}: {
  archivo?: File;
  cambiar: (a?: File) => void;
  bloquear: (valor: boolean) => void;
}) {
  const [error, avisar] = useState("");
  const [url, mostrar] = useState("");
  const [segundos, contar] = useState(0);
  const [estado, estadoDe] = useState<
    "libre" | "permiso" | "grabando" | "guardando"
  >("libre");
  const micro = useRef<MediaRecorder | null>(null);
  const peticion = useRef(0);
  const puedeGrabar =
    !!navigator.mediaDevices?.getUserMedia &&
    typeof MediaRecorder !== "undefined";
  useEffect(() => {
    if (!archivo) {
      mostrar("");
      return;
    }
    const src = URL.createObjectURL(archivo);
    mostrar(src);
    return () => URL.revokeObjectURL(src);
  }, [archivo]);
  useEffect(
    () => () => {
      peticion.current++;
      const m = micro.current;
      if (m) {
        m.onstop = null;
        if (m.state !== "inactive") m.stop();
        m.stream.getTracks().forEach((t) => t.stop());
      }
    },
    [],
  );
  function elegir(f?: File) {
    if (f && (!f.size || f.size > 12 * 1024 ** 2)) {
      avisar("Elige una nota de voz de hasta 12 MiB que contenga audio.");
      return;
    }
    avisar("");
    cambiar(f);
  }
  function liberar() {
    estadoDe("libre");
    bloquear(false);
    micro.current = null;
  }
  function detener() {
    const m = micro.current;
    if (m && m.state !== "inactive") {
      estadoDe("guardando");
      m.stop();
    }
  }
  useEffect(() => {
    if (estado !== "grabando") return;
    const inicio = Date.now();
    const timer = window.setInterval(() => {
      const s = Math.floor((Date.now() - inicio) / 1000);
      contar(s);
      if (s >= 59) detener();
    }, 250);
    return () => clearInterval(timer);
  }, [estado]);
  async function grabar() {
    avisar("");
    bloquear(true);
    estadoDe("permiso");
    const id = ++peticion.current;
    let stream: MediaStream | undefined;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (id !== peticion.current) {
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      const mimeType = [
        "audio/webm;codecs=opus",
        "audio/mp4",
        "audio/ogg;codecs=opus",
      ].find((tipo) => MediaRecorder.isTypeSupported(tipo));
      const m = new MediaRecorder(stream, mimeType ? { mimeType } : {});
      const partes: Blob[] = [];
      micro.current = m;
      m.ondataavailable = (e) => {
        if (e.data.size) partes.push(e.data);
      };
      m.onstop = () => {
        m.stream.getTracks().forEach((t) => t.stop());
        if (id !== peticion.current) return;
        const tipo = partes[0]?.type || m.mimeType;
        const ext = tipo.includes("mp4")
          ? "m4a"
          : tipo.includes("ogg")
            ? "ogg"
            : "webm";
        elegir(new File(partes, "nota-de-voz." + ext, { type: tipo }));
        liberar();
      };
      m.onerror = () => {
        if (id !== peticion.current) return;
        peticion.current++;
        m.stream.getTracks().forEach((t) => t.stop());
        liberar();
        avisar(
          "Se interrumpió la grabación. Inténtalo otra vez o adjunta un archivo.",
        );
      };
      contar(0);
      m.start();
      estadoDe("grabando");
    } catch {
      stream?.getTracks().forEach((t) => t.stop());
      if (id !== peticion.current) return;
      liberar();
      avisar(
        "No se pudo abrir el micrófono. Revisa el permiso del navegador o adjunta un audio.",
      );
    }
  }
  return (
    <div className="voz">
      <div className="par">
        <b className="flex gap-2 items-center">
          <AudioLines />
          Nota de voz
        </b>
        <small>Hasta 60 s · 12 MiB</small>
      </div>
      {archivo ? (
        <>
          <div className="par">
            <small>{archivo.name}</small>
            <button type="button" className="link" onClick={() => elegir()}>
              <Trash2 />
              Quitar
            </button>
          </div>
          <audio
            controls
            src={url || undefined}
            aria-label="Escuchar antes de enviar"
          />
          <label className="consentir">
            <input type="checkbox" required />
            Tengo permiso para usar esta voz en la simulación.
          </label>
        </>
      ) : estado === "libre" ? (
        <>
          <div className="opcionesVoz">
            {puedeGrabar && (
              <button type="button" className="sec" onClick={grabar}>
                <Mic />
                Grabar
              </button>
            )}
            <label className="sec">
              <Upload />
              Adjuntar audio
              <input
                type="file"
                accept=".mp3,.wav,.m4a,.mp4,.ogg,.opus,.webm,audio/*"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) elegir(f);
                  e.target.value = "";
                }}
              />
            </label>
          </div>
          <small>
            {puedeGrabar
              ? "Habla en español. Para facilitar la transcripción, usa menos de 30 segundos."
              : "Adjunta una grabación en español en WAV, MP3, WebM, M4A u OGG."}
          </small>
        </>
      ) : estado === "permiso" ? (
        <div className="par">
          Esperando permiso…{" "}
          <button
            type="button"
            className="link"
            onClick={() => {
              peticion.current++;
              liberar();
            }}
          >
            Cancelar
          </button>
        </div>
      ) : estado === "grabando" ? (
        <div className="par">
          <strong className="grabando">
            ● 00:{String(segundos).padStart(2, "0")}
          </strong>
          <button type="button" className="sec" onClick={detener}>
            <Square />
            Detener
          </button>
        </div>
      ) : (
        <span>Preparando la grabación…</span>
      )}
      {error && <span role="alert">{error}</span>}
    </div>
  );
}
