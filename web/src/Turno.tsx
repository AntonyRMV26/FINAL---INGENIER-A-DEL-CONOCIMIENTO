import { useState, FormEvent } from "react";
import { ShieldCheck, UserRoundPlus, ChevronRight } from "lucide-react";
import {
  Personal,
  Ficha,
  api,
  post,
  errorDe,
  activo,
  folio,
  nombre,
} from "./datos";

export const fecha = (v?: string) =>
  v
    ? new Date(v).toLocaleString("es-PE", {
        dateStyle: "short",
        timeStyle: "short",
        timeZone: "America/Lima",
      })
    : "Sin plazo";
export function Cuentas({
  equipo,
  refrescar,
}: {
  equipo: Personal;
  refrescar: () => void;
}) {
  const [clave, mostrar] = useState(""),
    [err, error] = useState("");
  async function agregar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const formulario = e.currentTarget;
    try {
      const r = await api<{ nombre: string; clave: string }>(
        "/equipo",
        post(Object.fromEntries(new FormData(formulario))),
      );
      mostrar(r.nombre + " · " + r.clave);
      formulario.reset();
      error("");
      refrescar();
    } catch (e) {
      error(errorDe(e));
    }
  }
  async function alternar(nombre: string, activo: boolean) {
    try {
      await api("/equipo/" + encodeURIComponent(nombre) + "?activo=" + activo, {
        method: "PATCH",
      });
      error("");
      refrescar();
    } catch (e) {
      error(errorDe(e));
    }
  }
  return (
    <div className="analisis">
      <section className="caja p-6 grid gap-5 content-start">
        <h2>
          <ShieldCheck /> {equipo.usuario} ·{" "}
          {equipo.supervisor ? "Supervisor" : "Operador"}
        </h2>
        <p>
          El supervisor administra las cuentas y reasigna tareas. Cada operador
          puede tomar una tarea libre, resolver sus tareas y revisar los
          incidentes.
        </p>
        {equipo.supervisor && (
          <form className="grid gap-4" onSubmit={agregar}>
            <label>
              Nombre del operador
              <input
                name="nombre"
                required
                minLength={2}
                maxLength={36}
                placeholder="Nombre o identificador"
              />
            </label>
            <button className="principal">
              <UserRoundPlus />
              Crear cuenta
            </button>
          </form>
        )}
        {clave && (
          <div className="grid gap-3">
            <strong>Guarda esta clave privada. Solo se muestra una vez.</strong>
            <code className="break-all">{clave}</code>
            <button className="sec" onClick={() => mostrar("")}>
              Ocultar clave
            </button>
          </div>
        )}
        {err && <p role="alert">{err}</p>}
      </section>
      <section className="caja p-6 grid gap-5 content-start">
        <h2>Personas con acceso</h2>
        {equipo.personas.map((p, i) => (
          <div className="par" key={p.nombre}>
            <strong>{p.nombre}</strong>
            <small>
              {i === 0 ? "Supervisor" : p.activo ? "Activo" : "Inactivo"}
            </small>
            {equipo.supervisor && i !== 0 && (
              <button
                className="sec"
                onClick={() => alternar(p.nombre, !p.activo)}
              >
                {p.activo ? "Desactivar" : "Reactivar"}
              </button>
            )}
          </div>
        ))}
      </section>
    </div>
  );
}

export function Turno({
  todos,
  equipo,
  abrir,
}: {
  todos: Ficha[];
  equipo: Personal;
  abrir: (id: string) => void;
}) {
  const [filtro, filtrar] = useState("abiertas");
  const tareas = todos
    .flatMap((f) => f.tareas.map((t) => ({ t, f })))
    .filter(
      ({ t, f }) =>
        (activo(f) || t.regla === "R07") &&
        !t.resuelta &&
        (filtro === "abiertas" ||
          (filtro === "mias" && t.responsable === equipo.usuario) ||
          (filtro === "vencidas" && t.vencida) ||
          (filtro === "libres" && !t.responsable)),
    )
    .sort(
      (a, b) =>
        Number(b.t.vencida) - Number(a.t.vencida) ||
        (a.t.plazo || "z").localeCompare(b.t.plazo || "z"),
    );
  const necesidades = todos
    .filter(activo)
    .flatMap((f) =>
      f.necesidades
        .filter((n) => n.estado !== "DESCARTADA")
        .map((n) => ({ n, f })),
    );
  return (
    <div className="analisis">
      <section className="caja">
        <div className="cab">
          <h2>
            Tareas <span>{tareas.length}</span>
          </h2>
          <select
            aria-label="Estado de tareas"
            value={filtro}
            onChange={(e) => filtrar(e.target.value)}
          >
            <option value="abiertas">Pendientes</option>
            <option value="mias">Mis tareas</option>
            <option value="vencidas">Vencidas</option>
            <option value="libres">Sin asignar</option>
          </select>
        </div>
        {!tareas.length && (
          <p className="vacio">No hay tareas con este filtro.</p>
        )}
        {tareas.map(({ t, f }) => (
          <button
            className="fila"
            key={f.id + t.clave}
            onClick={() => abrir(f.id)}
          >
            <div className="min-w-0">
              <small>
                {folio(f)} · {nombre(f)}
              </small>
              <h3>{t.descripcion}</h3>
              <p>
                {t.responsable || "Sin asignar"} · {fecha(t.plazo)}
              </p>
              {t.vencida && <b className="badge P1">R10 · Plazo vencido</b>}
            </div>
            <ChevronRight />
          </button>
        ))}
      </section>
      <section className="caja">
        <div className="cab">
          <h2>Cobertura por grupo</h2>
          <small>Saldo por unidad</small>
        </div>
        {!necesidades.length && (
          <p className="vacio">Sin solicitudes pendientes de registro.</p>
        )}
        {necesidades.map(({ n, f }) => (
          <button
            className="fila"
            key={f.id + n.clave}
            onClick={() => abrir(f.id)}
          >
            <div className="min-w-0">
              <small>
                {folio(f)} · {nombre(f)}
              </small>
              <h3>
                {n.item || n.nombre}
                {n.grupo ? " · " + n.grupo : ""}
              </h3>
              <p>
                {n.cantidad
                  ? n.atendido +
                    " de " +
                    n.cantidad +
                    " " +
                    n.unidad +
                    " · Faltan " +
                    (n.cantidad - n.atendido)
                  : "Por cuantificar · Sin saldo confirmado"}
              </p>
              {n.cantidad && (
                <progress
                  max={n.cantidad}
                  value={n.atendido}
                  aria-label="Cobertura"
                  className="w-full accent-teal-700"
                />
              )}
            </div>
            <ChevronRight />
          </button>
        ))}
      </section>
    </div>
  );
}
