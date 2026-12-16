import { useEffect, useState, useRef, FormEvent } from "react";
import { fecha } from "./Turno";
import { Personal } from "./datos";
import { FileDown, X, CheckCircle2 } from "lucide-react";
import {
  api,
  Ficha,
  ruta,
  niveles,
  activo,
  post,
  folio,
  nombre,
  estados,
  errorDe,
  transcripcion,
} from "./datos";

function Escucha({ f }: { f: Ficha }) {
  const a = f.modelos.audio;
  const res = a.resultado;
  const texto = a.analisis?.resultado;
  return (
    <div className="voz">
      <div className="par">
        <b>Nota de voz</b>
        <small>
          Whisper Small{" "}
          {res?.duracion_s && "· " + res.duracion_s.toFixed(1) + " s"}
        </small>
      </div>
      <audio
        controls
        preload="none"
        aria-label="Escuchar nota de voz"
        src={ruta + "/incidentes/" + f.id + "/audio"}
      />
      {a.correccion && (
        <small>
          Revisión {a.revision_texto} · {a.correccion.autor} ·{" "}
          {a.correccion.motivo}
        </small>
      )}
      {!a.correccion && a.estado !== "OK" && (
        <strong className="aviso">
          {a.avisos.includes("SIN_VOZ")
            ? "Sin voz detectable"
            : "Pendiente de escucha. Se excluyó del análisis automático de texto."}
        </strong>
      )}
      {transcripcion(f) && <p>“{transcripcion(f)}”</p>}
      {a.correccion && (
        <details>
          <summary>Transcripción automática · {a.estado}</summary>
          <p>{res?.transcripcion || "Sin texto automático"}</p>
        </details>
      )}
      {a.analisis && (
        <b>BETO sobre voz · {texto?.urgencia || a.analisis.estado}</b>
      )}
      {texto?.necesidades?.map((n, i) => (
        <div key={i}>
          {n.codigo} · {n.intencion} <small>“{n.fragmento}”</small>
        </div>
      ))}
      {res?.urgencia_experimental && (
        <small>
          TF-IDF experimental sobre la transcripción original ·{" "}
          {res.urgencia_experimental}. Sin efecto en la prioridad.
        </small>
      )}
    </div>
  );
}

const nombres: Record<string, string> = {
  U: "Urgencia",
  D: "Daño",
  N: "Necesidad",
  M: "Lluvia",
  T: "Espera",
};
type Accion = {
  operacion: string;
  accion: string;
  codigo: string;
  label: string;
};
export default function Detalle({
  id,
  cerrar,
  recargar,
  equipo,
  todos,
}: {
  id: string;
  cerrar: () => void;
  recargar: () => void;
  equipo: Personal;
  todos: Ficha[];
}) {
  const [f, set] = useState<Ficha>(),
    [err, error] = useState(""),
    [op, elegir] = useState<Accion>();
  const [espera, guardar] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null),
    url = "/incidentes/" + id;
  async function cargar() {
    try {
      set(await api<Ficha>(url));
    } catch (e) {
      error(errorDe(e));
    }
  }
  useEffect(() => {
    dialog.current?.showModal();
    cargar();
  }, [id]);
  function accion(label: string, accion: string, codigo = "") {
    return (
      <button
        key={accion + codigo}
        className="sec"
        onClick={() => {
          error("");
          elegir({ accion, codigo, label, operacion: crypto.randomUUID() });
          dialog.current?.scrollTo(0, 0);
        }}
      >
        {label}
      </button>
    );
  }
  async function enviar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const datos = Object.fromEntries(new FormData(e.currentTarget));
    const otra =
      op?.accion === "separar"
        ? f?.fuentes?.find((x) => x.id === op?.codigo)
        : todos.find((x) => x.id === (datos.codigo || op?.codigo));
    const revisionAjena = ["separar", "vincular"].includes(op?.accion || "")
      ? otra?.revision
      : undefined;
    guardar(true);
    try {
      await api(
        url + "/revisiones",
        post({
          revision: f?.revision,
          accion: op?.accion,
          codigo: op?.codigo,
          otra_revision: revisionAjena,
          operacion: op?.operacion,
          ...datos,
          plazo: datos.plazo ? String(datos.plazo) + ":00-05:00" : undefined,
        }),
      );
      elegir(undefined);
      error("");
      await cargar();
      recargar();
    } catch (e) {
      error(errorDe(e));
    } finally {
      guardar(false);
    }
  }
  const actual = f?.necesidades.find((n) => n.clave === op?.codigo);
  const candidatos = todos.filter(
    (x) => activo(x) && x.id !== id && !x.fuentes?.length,
  );
  const p = f?.prioridad,
    mod = f?.modelos;
  return (
    <dialog
      ref={dialog}
      className="detalle"
      onCancel={cerrar}
      aria-label="Detalle de incidente"
    >
      <div className="cab">
        <h2>
          {f ? folio(f) + " · " + estados[f.situacion] : "Cargando ficha"}
        </h2>
        <div className="flex gap-4">
          {f && (
            <a
              className="link"
              target="_blank"
              href={ruta + url + "/informe?revision=" + f.revision}
            >
              <FileDown />
              PDF
            </a>
          )}
          <button onClick={cerrar} aria-label="Cerrar ficha">
            <X />
          </button>
        </div>
      </div>
      {op ? (
        <form onSubmit={enviar} className="grid gap-4 p-6">
          <h2>
            {op.label} {actual?.nombre}
          </h2>
          {op.accion === "actualizar_urgencia" && (
            <p>
              La nueva evaluación de {f?.alertas_nuevas?.join(" y ")} activa la
              revisión inmediata P1. Se conservarán el análisis anterior, las
              correcciones y los ajustes manuales.
            </p>
          )}
          {op.accion === "vincular" && (
            <>
              <label>
                Ficha que se unirá a {folio(f!)}
                <select name="codigo" defaultValue={op.codigo} required>
                  <option value="">Selecciona una ficha</option>
                  {candidatos.map((x) => (
                    <option key={x.id} value={x.id}>
                      {folio(x)} · {nombre(x)}
                    </option>
                  ))}
                </select>
              </label>
              <p>
                Comprueba la fuente y el grupo antes de unir. La ficha elegida
                dejará de contarse por separado y conservará su historial.
              </p>
            </>
          )}
          {op.accion === "asignar" && (
            <>
              <label>
                Responsable
                <select name="responsable" defaultValue={equipo.usuario}>
                  {equipo.personas
                    .filter(
                      (x) =>
                        x.activo &&
                        (equipo.supervisor || x.nombre === equipo.usuario),
                    )
                    .map((x) => (
                      <option key={x.nombre}>{x.nombre}</option>
                    ))}
                </select>
              </label>
              <label>
                Vencimiento en Lima
                <input type="datetime-local" required name="plazo" />
              </label>
              <small>
                El plazo usa la hora real del turno. La lluvia corresponde al
                escenario histórico.
              </small>
            </>
          )}
          {op.accion === "transcribir" && f && (
            <>
              <audio
                controls
                aria-label="Escuchar nota de voz"
                src={ruta + url + "/audio"}
              />
              <label>
                Transcripción revisada
                <textarea
                  name="transcripcion"
                  required
                  rows={5}
                  maxLength={4000}
                  defaultValue={transcripcion(f)}
                />
              </label>
              <p>
                BETO analizará esta versión. Se conservarán el audio, la
                transcripción original y las decisiones del operador.
              </p>
            </>
          )}
          {op.accion === "corregir" && (
            <>
              <label>
                Urgencia
                <select name="urgencia" defaultValue={f?.correccion?.urgencia}>
                  {["AUTO", "ALTA", "MEDIA", "BAJA", "DESCONOCIDA"].map((v) => (
                    <option key={v}>{v}</option>
                  ))}
                </select>
              </label>
              <label>
                Daño
                <select name="dano" defaultValue={f?.correccion?.dano}>
                  {["AUTO", "POCO_O_NULO", "LEVE", "SEVERO", "DESCONOCIDO"].map(
                    (v) => (
                      <option key={v} value={v}>
                        {v === "DESCONOCIDO"
                          ? "Desconocido · imagen no evaluable"
                          : v}
                      </option>
                    ),
                  )}
                </select>
              </label>
              <p>
                Si la imagen es ficticia o ajena al incidente, elige daño
                desconocido para dejar ese factor pendiente. AUTO restaura la
                estimación original.
              </p>
            </>
          )}
          {op.accion === "agregar" && (
            <label>
              Categoría
              <select name="codigo">
                {Object.entries({
                  WATER: "Agua y saneamiento",
                  FOOD: "Alimentos",
                  SHELTER: "Alojamiento",
                  CLOTHING: "Abrigo",
                  HEALTH: "Salud",
                  RESCUE: "Rescate",
                  OTHER: "Otra",
                }).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
            </label>
          )}
          {op.accion === "ubicar" && (
            <>
              <label>
                Referencia
                <input
                  name="referencia"
                  required
                  maxLength={120}
                  defaultValue={f?.meta.referencia}
                />
              </label>
              <label>
                Latitud
                <input
                  name="lat"
                  type="number"
                  step="any"
                  required
                  min={-90}
                  max={90}
                  defaultValue={f?.meta.lat ?? undefined}
                />
              </label>
              <label>
                Longitud
                <input
                  name="lon"
                  type="number"
                  step="any"
                  required
                  min={-180}
                  max={180}
                  defaultValue={f?.meta.lon ?? undefined}
                />
              </label>
            </>
          )}
          {op.accion === "revertir" && (
            <label>
              Entrega original
              <select required name="referencia">
                {f?.atenciones
                  .filter(
                    (x) => x.accion === "atender" && x.codigo === op.codigo,
                  )
                  .map((x) => (
                    <option value={x.referencia} key={x.referencia}>
                      {x.referencia} · {x.cantidad} {x.unidad}
                    </option>
                  ))}
              </select>
            </label>
          )}

          {op.accion === "prioridad" && (
            <label>
              Prioridad
              <select name="codigo">
                {Object.entries({
                  ...niveles,
                  AUTO: "Usar cálculo de SIRA",
                }).map(([k, v]) => (
                  <option key={k} value={k}>
                    {k} · {v}
                  </option>
                ))}
              </select>
            </label>
          )}
          {op.accion === "cuantificar" && (
            <>
              <label>
                Grupo beneficiario
                <input
                  defaultValue={actual?.grupo}
                  name="grupo"
                  required
                  maxLength={90}
                />
              </label>
              <label>
                Artículo
                <input
                  name="item"
                  required
                  maxLength={80}
                  defaultValue={actual?.item || actual?.nombre}
                />
              </label>
              <label>
                Periodo de referencia
                <input
                  name="periodo"
                  required
                  maxLength={70}
                  defaultValue={actual?.periodo || "Turno actual"}
                />
              </label>
              <label>
                Unidad
                <input
                  defaultValue={actual?.unidad}
                  name="unidad"
                  required
                  maxLength={30}
                />
              </label>
            </>
          )}
          {op.accion === "atender" && (
            <label>
              Referencia única de entrega
              <input name="referencia" required maxLength={90} />
            </label>
          )}
          {["atender", "revertir", "cuantificar"].includes(op.accion) && (
            <label>
              Cantidad
              <input name="cantidad" type="number" min={1} required />
            </label>
          )}
          <label>
            Motivo de la decisión
            <textarea
              name="motivo"
              minLength={3}
              required
              maxLength={400}
              autoFocus
            />
          </label>
          <button disabled={espera} className="principal">
            Guardar revisión
          </button>
          <button
            type="button"
            className="link"
            onClick={() => {
              elegir(undefined);
              error("");
            }}
          >
            Cancelar
          </button>
        </form>
      ) : (
        f &&
        p &&
        mod && (
          <div className="contenido">
            <section>
              <div className="flex items-center gap-3">
                <span className={"badge " + p.visible}>{p.visible}</span>
                <h2>{nombre(f)}</h2>
              </div>
              <p>{f.meta.texto || "Sin mensaje escrito"}</p>
              {activo(f) && !!f.alertas_nuevas?.length && (
                <div className="aviso grid gap-2">
                  <b>
                    Posible peligro en {f.alertas_nuevas.join(" y ")} · Revisar
                    de inmediato
                  </b>
                  <span>
                    Las reglas actuales indican P1. Esta ficha conserva el
                    cálculo anterior.
                  </span>
                  {accion("Reevaluar urgencia", "actualizar_urgencia")}
                </div>
              )}
              <small>
                {f.meta.ejemplo ? "Ejemplo simulado" : "Envío de demostración"}{" "}
                ·{" "}
                {f.meta.lat != null
                  ? f.meta.lat + ", " + f.meta.lon
                  : "Sin punto en el mapa"}
              </small>
              {f.audio && <Escucha f={f} />}
              {f.foto && (
                <>
                  <img src={ruta + url + "/foto"} alt="Fotografía enviada" />
                  <small>
                    {f.correccion?.dano === "DESCONOCIDO"
                      ? "Daño desconocido por revisión humana. La estimación visual quedó fuera del cálculo."
                      : "El modelo estima daño visible y no verifica la autenticidad de la foto. Si la imagen no corresponde, usa Corregir evaluación."}
                  </small>
                </>
              )}
              <div className="acciones">
                {activo(f) && (
                  <>
                    {f.audio &&
                      !mod.audio.avisos.includes("SIN_VOZ") &&
                      accion("Revisar transcripción", "transcribir")}
                    {accion("Corregir evaluación", "corregir")}
                    {accion("Editar ubicación", "ubicar")}
                    {candidatos.length > 0 && accion("Unir fichas", "vincular")}
                  </>
                )}
                {f.situacion === "CONFIRMADO" &&
                  accion("Dar seguimiento", "seguimiento")}
                {f.situacion === "PROPUESTO" &&
                  accion("Iniciar revisión", "revisar")}
                {f.situacion === "EN_REVISION" && (
                  <>
                    {accion("Confirmar", "confirmar")}
                    {accion("Descartar", "descartar")}
                  </>
                )}
                {["CONFIRMADO", "SEGUIMIENTO"].includes(f.situacion) &&
                  accion("Cerrar incidente", "cerrar")}
                {activo(f)
                  ? accion("Ajustar prioridad", "prioridad")
                  : accion("Reabrir", "reabrir")}
              </div>
            </section>
            <section>
              <h3>Prioridad calculada · {p.nivel}</h3>
              {f.reglas_texto && (
                <small>Reglas de texto · {f.reglas_texto}</small>
              )}
              {p.peligro && (
                <strong className="aviso">
                  R01 · Revisar la mención de peligro de inmediato.
                </strong>
              )}
              <p>
                Intervalo de {p.min.toFixed(1)} a {p.max.toFixed(1)} sobre 100.
                Los datos pendientes amplían el intervalo.
              </p>
              <div className="factores">
                {Object.entries(p.factores).map(([k, v]) => (
                  <div key={k}>
                    {nombres[k]}
                    <b>{v == null ? "—" : v.toFixed(2)}</b>
                  </div>
                ))}
              </div>
            </section>
            <section>
              <h3>Evidencia de los modelos</h3>
              <p>Texto · {mod.texto.resultado?.urgencia || "Sin análisis"}</p>
              {mod.texto.resultado?.necesidades?.map((n, i) => (
                <div key={i}>
                  <b>
                    {n.codigo} · {n.intencion}
                  </b>
                  <p>“{n.fragmento}”</p>
                </div>
              ))}
              <p>
                Imagen ·{" "}
                {mod.imagen.estado === "REVISAR"
                  ? "Daño sin determinar · Revisión necesaria"
                  : mod.imagen.resultado?.severidad ||
                    (f.foto ? "No se pudo analizar" : "Sin fotografía")}
              </p>
              {mod.imagen.estado === "REVISAR" &&
                mod.imagen.resultado?.scores && (
                  <small>
                    {mod.imagen.avisos.includes("RESOLUCION_BAJA")
                      ? "Resolución de imagen insuficiente."
                      : "Ninguna categoría alcanzó el umbral del modelo."}{" "}
                    {Object.entries(mod.imagen.resultado.scores)
                      .map(
                        ([k, v]) =>
                          k.replaceAll("_", " ").toLowerCase() +
                          " " +
                          (v * 100).toFixed(1).replace(".", ",") +
                          " %",
                      )
                      .join(" · ")}
                  </small>
                )}
              <p>
                GRU ·{" "}
                {mod.serie_temporal.resultado
                  ? mod.serie_temporal.resultado.acumulado_mm?.toFixed(2) +
                    " mm en 6 h · Histórico, sin efecto en prioridad"
                  : "Sin cobertura para este reporte"}
              </p>
              <p>
                Audio ·{" "}
                {f.audio
                  ? mod.audio.correccion
                    ? "Revisado por el operador"
                    : mod.audio.estado
                  : "Sin nota de voz"}
              </p>
            </section>
            <section>
              <div className="par">
                <h3>Necesidades</h3>
                {activo(f) && accion("Agregar necesidad", "agregar")}
              </div>
              {!f.necesidades.length && <p>No se detectaron solicitudes.</p>}
              {f.necesidades.map((n) => (
                <div key={n.clave}>
                  <b>{n.nombre}</b> · {n.estado}
                  {n.cantidad && (
                    <p>
                      {n.grupo} · {n.atendido} de {n.cantidad} {n.unidad} ·
                      Saldo {n.cantidad - n.atendido}
                    </p>
                  )}
                  {activo(f) && (
                    <div className="acciones">
                      {n.estado === "DETECTADA" &&
                        accion("Verificar", "verificar", n.clave)}
                      {n.estado === "EN_VERIFICACION" && (
                        <>
                          {accion("Confirmar cantidad", "cuantificar", n.clave)}
                          {!n.atendido &&
                            accion("Descartar solicitud", "rechazar", n.clave)}
                        </>
                      )}
                      {["CONFIRMADA", "ATENDIDA", "DESCARTADA"].includes(
                        n.estado,
                      ) && accion("Reevaluar", "reevaluar", n.clave)}
                      {["CONFIRMADO", "SEGUIMIENTO"].includes(f.situacion) && (
                        <>
                          {n.estado === "CONFIRMADA" &&
                            accion("Registrar entrega", "atender", n.clave)}
                          {n.atendido > 0 &&
                            accion("Revertir entrega", "revertir", n.clave)}
                        </>
                      )}
                    </div>
                  )}
                </div>
              ))}
              {f.atenciones.map((m, i) => (
                <p key={i}>
                  {m.accion === "revertir" ? "Reversión" : "Entrega"} ·{" "}
                  {m.referencia} · {m.cantidad} {m.unidad} · {m.autor} ·{" "}
                  {fecha(m.hora)}
                </p>
              ))}
            </section>
            <section>
              <h3>Tareas</h3>
              {f.tareas.map((t) => (
                <div key={t.clave} className="grid gap-2">
                  <div className="par">
                    <strong>{t.descripcion}</strong>
                    {t.resuelta && <CheckCircle2 />}
                  </div>
                  <small>
                    {t.estado} · {t.responsable || "Sin asignar"} ·{" "}
                    {fecha(t.plazo)}
                  </small>
                  {t.vencida && (
                    <span className="aviso">
                      R10 · Plazo vencido. Contactar al responsable.
                    </span>
                  )}
                  {activo(f) && !t.resuelta && (
                    <div className="acciones">
                      {(equipo.supervisor ||
                        !t.responsable ||
                        t.responsable === equipo.usuario) &&
                        accion(
                          t.responsable ? "Reasignar" : "Asignar",
                          "asignar",
                          t.clave,
                        )}
                      {(equipo.supervisor ||
                        t.responsable === equipo.usuario) && (
                        <>
                          {t.estado === "ASIGNADA" &&
                            accion("Iniciar tarea", "empezar", t.clave)}
                          {accion("Resolver", "resolver", t.clave)}
                        </>
                      )}
                      {equipo.supervisor &&
                        accion("Cancelar tarea", "cancelar", t.clave)}
                    </div>
                  )}
                </div>
              ))}
            </section>
            {f.correccion && (
              <section>
                <h3>Revisión de evidencia</h3>
                <p>
                  {f.correccion.autor} · {f.correccion.urgencia} ·{" "}
                  {f.correccion.dano}
                </p>
                {f.correccion.motivo}
              </section>
            )}
            {f.notas?.map((x, i) => (
              <section key={i}>
                <h3>Aclaración del reportante</h3>
                <p>{x.texto}</p>
              </section>
            ))}
            {f.fuentes?.map((x) => (
              <section key={x.id}>
                <h3>
                  {folio(x)} · {nombre(x)}
                </h3>
                <p>{x.meta.texto}</p>
                {x.audio && <Escucha f={x} />}
                {x.foto && (
                  <img
                    alt="Evidencia vinculada"
                    src={ruta + "/incidentes/" + x.id + "/foto"}
                  />
                )}
                <small>
                  {x.repetida
                    ? "Fuente repetida"
                    : x.independiente
                      ? "Fuente independiente confirmada"
                      : "Independencia por verificar"}
                </small>
                {activo(f) && (
                  <div className="acciones">
                    {!x.repetida &&
                      !x.independiente &&
                      accion("Confirmar independencia", "independiente", x.id)}
                    {accion("Separar ficha", "separar", x.id)}
                  </div>
                )}
              </section>
            ))}
            {!!f.coincidencias?.length && (
              <section>
                <h3>R04 · Coincidencias para revisar</h3>
                <small>
                  Comparación experimental con ejemplos simulados. Los reportes
                  siguen separados.
                </small>
                {f.coincidencias.map((par) => (
                  <div key={par.numero}>
                    <b>
                      I-{String(par.numero).padStart(3, "0")} · {par.lugar} ·{" "}
                      {par.situacion === "CERRADO"
                        ? "R07 · Revisar posible reapertura"
                        : par.sugerencia}
                    </b>
                    <p>{par.otro}</p>
                    {activo(f) && (
                      <div className="acciones">
                        {candidatos.some((x) => x.id === par.id) &&
                          accion("Revisar unión", "vincular", par.id)}
                        {accion("Mantener separados", "ignorar", par.id)}
                      </div>
                    )}
                    <small>
                      {Math.round(par.metros)} m · {Math.round(par.minutos)} min{" "}
                      {par.usa_recepcion ? "(hora de recepción)" : ""} ·
                      Similitud {par.similitud.toFixed(3)}
                    </small>
                  </div>
                ))}
              </section>
            )}
            <section>
              <h3>Historial</h3>
              {f.historial?.map((h) => (
                <p key={h.revision}>
                  <a
                    className="link"
                    href={ruta + url + "/informe?revision=" + h.revision}
                    target="_blank"
                  >
                    v{h.revision}
                  </a>{" "}
                  · {h.autor} · {h.motivo}
                </p>
              ))}
            </section>
          </div>
        )
      )}
      {err && <div role="alert">{err}</div>}
    </dialog>
  );
}
