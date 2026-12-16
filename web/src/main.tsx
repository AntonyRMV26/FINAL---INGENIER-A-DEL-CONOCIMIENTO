import { useEffect, useState, FormEvent } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  ListChecks,
  Users,
  LayoutDashboard,
  ChartNoAxesColumn,
  Plus,
  MapPin,
  Search,
  ChevronRight,
  CalendarDays,
  ClipboardList,
  TriangleAlert,
  MapPinned,
  LogOut,
  CloudRain,
  LocateOff,
  FileImage,
  Mic,
  SlidersHorizontal,
  MessagesSquare,
  RefreshCw,
} from "lucide-react";
import {
  BarChart,
  Bar,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import "@fontsource-variable/manrope";
import "@fontsource-variable/inter";
import {
  Ficha,
  Datos,
  Servicio,
  activo,
  api,
  post,
  errorDe,
  nombre,
  folio,
  estados,
  hora,
  niveles,
  transcripcion,
} from "./datos";
import { Turno, Cuentas } from "./Turno";
import { Personal } from "./datos";
import Mapa from "./Mapa";
import Reporte from "./Reporte";
import Detalle from "./Detalle";
import "./style.css";

const reportar = location.pathname === "/reportar";
const acceso = new URLSearchParams(location.hash.slice(1)).get("acceso");
if (acceso) history.replaceState(null, "", location.pathname);
function Logo() {
  return (
    <a className="logo" href="/" aria-label="SIRA Inicio">
      <svg
        width="43"
        height="34"
        viewBox="0 0 46 34"
        fill="none"
        aria-hidden="true"
      >
        <path
          d="M2 26 15 7l7 10 7-13 15 22"
          stroke="currentColor"
          strokeWidth="3.6"
          strokeLinejoin="round"
        />
        <path
          d="M3 26h13l4-7 5 11 5-9 3 5h10"
          stroke="#5CE0C7"
          strokeWidth="3.6"
          strokeLinejoin="round"
        />
      </svg>
      SIRA
    </a>
  );
}
function App() {
  const [rol, setRol] = useState<boolean>(),
    [error, setError] = useState(""),
    [vista, setVista] = useState("Panel");
  const [equipo, guardarEquipo] = useState<Personal>();
  const [salud, setSalud] = useState(false);
  async function sesion(clave?: string) {
    try {
      if (clave) await api("/sesion", post({ clave }));
      const s = await api<{
        operador: boolean;
        worker: boolean;
        modelos: boolean;
      }>("/salud");
      if (s.operador) guardarEquipo(await api<Personal>("/equipo"));
      else guardarEquipo(undefined);
      setRol(s.operador);
      setSalud(s.worker && s.modelos);
      setError("");
    } catch (e) {
      setRol(false);
      setError(errorDe(e));
    }
  }
  useEffect(() => {
    sesion(acceso || undefined);
  }, []);
  async function entrar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    await sesion(String(new FormData(e.currentTarget).get("clave")));
  }
  return (
    <>
      <header>
        <div className="barra ancho">
          <Logo />
          {rol && !reportar && (
            <nav>
              {[LayoutDashboard, ListChecks, ChartNoAxesColumn, Users].map(
                (Icon, i) => {
                  const v = ["Panel", "Seguimiento", "Análisis", "Equipo"][i];
                  return (
                    <button
                      key={v}
                      className={vista === v ? "elegida" : ""}
                      onClick={() => setVista(v)}
                    >
                      <Icon />
                      {v}
                    </button>
                  );
                },
              )}
            </nav>
          )}
          <div className="flex items-center gap-4 ml-auto">
            <span className="demo">
              <i />
              Simulación
            </span>
            {rol && !reportar && (
              <>
                <span className="operador">
                  <b>{equipo?.usuario.slice(0, 2).toUpperCase()}</b>
                  {equipo?.usuario}
                </span>
                <button
                  title="Cerrar sesión"
                  onClick={async () => {
                    await api("/sesion", { method: "DELETE" });
                    setRol(false);
                    setVista("Panel");
                    guardarEquipo(undefined);
                  }}
                >
                  <LogOut />
                </button>
              </>
            )}
          </div>
        </div>
      </header>
      {reportar ? (
        <Reporte operador={!!rol} />
      ) : rol ? (
        <Panel
          vista={vista}
          equipo={equipo!}
          salud={salud}
          refrescar={sesion}
        />
      ) : rol === false ? (
        <main className="ingreso">
          <form onSubmit={entrar} className="caja p-8 grid gap-5">
            <div className="kicker">
              <MapPin /> Huancayo, Junín
            </div>
            <h1>Acceso de operadores</h1>
            <p>Revisa los incidentes del escenario de simulación de SIRA.</p>
            <label>
              Clave del operador
              <input
                type="password"
                name="clave"
                autoComplete="current-password"
                required
              />
            </label>
            {error && <p role="alert">{error}</p>}
            <button className="principal">
              Ingresar al panel <ChevronRight />
            </button>
            <a href="/reportar" className="link">
              Enviar un reporte ciudadano
            </a>
          </form>
        </main>
      ) : (
        <main>Cargando SIRA…</main>
      )}
    </>
  );
}
function Panel({
  vista,
  equipo,
  salud,
  refrescar,
}: {
  vista: string;
  equipo: Personal;
  salud: boolean;
  refrescar: () => void;
}) {
  const [datos, set] = useState<Datos>(),
    [servicio, serv] = useState<Servicio>(),
    [err, error] = useState("");
  const [buscar, busca] = useState(""),
    [filtro, filtrar] = useState("activos"),
    [hover, resaltar] = useState<string>();
  const [id, abrir] = useState(""),
    [movil, mapa] = useState(false);
  async function cargar() {
    try {
      let d = await api<Datos>("/incidentes?limite=250");
      while (d.items.length + d.cola < d.total) {
        const otra = await api<Datos>(
          "/incidentes?limite=250&desde=" + d.items.length,
        );
        if (!otra.items.length) break;
        d.items.push(...otra.items);
      }
      set(d);
      serv(await api<Servicio>("/versiones"));
      error("");
    } catch (e) {
      error(errorDe(e));
    }
  }
  useEffect(() => {
    cargar();
    const t = setInterval(() => {
      cargar();
      refrescar();
    }, 6500);
    return () => clearInterval(t);
  }, []);
  const todos = datos?.items || [],
    activos = todos.filter(activo);
  const lista = todos.filter((f) => {
    if (filtro === "archivados" ? activo(f) : !activo(f)) return false;
    if (filtro === "sin" && f.meta.lat != null) return false;
    if (filtro === "voz" && !(f.audio || f.fuentes?.some((x) => x.audio)))
      return false;
    if (filtro.startsWith("P") && f.prioridad.visible !== filtro) return false;
    return [
      nombre(f),
      folio(f),
      f.id,
      transcripcion(f),
      f.meta.texto,
      ...f.necesidades.map((n) => n.nombre),
      ...(f.fuentes || []).map((x) =>
        [x.id, x.meta.referencia, x.meta.texto, transcripcion(x)].join(" "),
      ),
    ]
      .join(" ")
      .toLowerCase()
      .includes(buscar.trim().toLowerCase());
  });
  if (filtro === "recientes") lista.sort((a, b) => b.numero - a.numero);
  const urgentes = activos.filter((f) => f.prioridad.visible === "P1").length,
    pv = activos.filter((f) => f.prioridad.visible === "PV").length;
  const sin = activos.filter((f) => f.meta.lat == null).length;
  const mm = servicio?.clima?.resultado?.acumulado_mm;
  const resumen: [string, number, string, typeof ClipboardList, string][] = [
    ["Activos", activos.length, "activos", ClipboardList, "azul"],
    ["Revisión inmediata", urgentes, "P1", TriangleAlert, "rojo"],
    ["Por verificar", pv, "PV", MessagesSquare, "ambar"],
    ["Sin ubicación", sin, "sin", LocateOff, "gris"],
  ];
  return (
    <main className="ancho">
      <div className="titulo">
        <div>
          <div className="kicker">
            <MapPin /> Huancayo, Junín <span /> <CalendarDays /> 9 nov 2025 ·
            12:00 PET
          </div>
          <h1>
            {
              {
                Panel: "Panel de incidentes",
                Análisis: "Análisis del escenario",
                Seguimiento: "Tareas y cobertura",
                Equipo: "Equipo de operaciones",
              }[vista]
            }
          </h1>
        </div>
        <a href="/reportar" className="principal">
          <Plus />
          Nuevo reporte
        </a>
      </div>
      {err && (
        <div role="alert">
          {err} <button onClick={cargar}>Reintentar</button>
        </div>
      )}
      {!salud && (
        <p role="alert">
          El servicio de análisis está desconectado. Los envíos quedarán en
          cola.
        </p>
      )}
      {!datos ? (
        <p>Cargando incidentes…</p>
      ) : vista === "Equipo" ? (
        <Cuentas equipo={equipo} refrescar={refrescar} />
      ) : vista === "Seguimiento" ? (
        <Turno todos={todos} equipo={equipo} abrir={abrir} />
      ) : vista === "Análisis" ? (
        <Analisis todos={todos} s={servicio} />
      ) : (
        <>
          <section className="resumen caja">
            {resumen.map(([label, valor, k, Icon, tipo]) => (
              <button
                key={k}
                className={"dato " + tipo}
                aria-pressed={filtro === k}
                onClick={() => {
                  filtrar(filtro === k ? "activos" : k);
                  busca("");
                }}
              >
                <div className="icono">
                  <Icon />
                </div>
                <div>
                  <span>{label}</span>
                  <strong>{valor}</strong>
                </div>
              </button>
            ))}
          </section>
          <div className="busqueda">
            <label className="buscar">
              <Search />
              <input
                aria-label="Buscar incidentes"
                placeholder="Buscar por zona, código o necesidad"
                value={buscar}
                onChange={(e) => busca(e.target.value)}
              />
            </label>
            <label className="filtro">
              <SlidersHorizontal />
              <select
                aria-label="Filtrar reportes"
                value={filtro}
                onChange={(e) => filtrar(e.target.value)}
              >
                <option value="activos">Todos los activos</option>
                <option value="recientes">Más recientes</option>
                <option value="voz">Con nota de voz</option>
                {Object.entries(niveles).map(([k, v]) => (
                  <option key={k} value={k}>
                    {k} · {v}
                  </option>
                ))}
                <option value="sin">Sin ubicación</option>
                <option value="archivados">Archivados</option>
              </select>
            </label>
            <div
              className="clima"
              title="GRU · ERA5 · Corte histórico sin efecto en la prioridad"
            >
              <CloudRain />
              Lluvia histórica · 6 h{" "}
              <b>
                {mm != null
                  ? mm.toFixed(2).replace(".", ",") + " mm"
                  : "Sin datos"}
              </b>
            </div>
          </div>
          <div className="soloMovil">
            <button aria-pressed={!movil} onClick={() => mapa(false)}>
              Bandeja
            </button>
            <button aria-pressed={movil} onClick={() => mapa(true)}>
              Mapa
            </button>
          </div>
          <div className={"principalGrid " + (movil ? "verMapa" : "")}>
            <section className="caja bandeja">
              <div className="cab">
                <h2>
                  Bandeja de revisión <span>{lista.length}</span>
                </h2>
                <small>
                  {datos.cola
                    ? datos.cola + " en cola"
                    : filtro === "recientes"
                      ? "Por recepción"
                      : "Por prioridad"}
                </small>
              </div>
              <div className="filas">
                {lista.map((f) => (
                  <button
                    key={f.id}
                    onClick={() => abrir(f.id)}
                    onMouseEnter={() => resaltar(f.id)}
                    onMouseLeave={() => resaltar(undefined)}
                    className="fila"
                  >
                    <div className="colid">
                      <b className={"badge " + f.prioridad.visible}>
                        {f.prioridad.visible}
                      </b>
                      <small>{folio(f)}</small>
                    </div>
                    <div className="min-w-0">
                      <h3>{nombre(f)}</h3>
                      <p>
                        {f.meta.texto ||
                          transcripcion(f) ||
                          (f.audio
                            ? "Nota de voz para revisar"
                            : "Reporte fotográfico")}
                      </p>
                      <aside>
                        {f.foto && <FileImage />}
                        {f.audio && <Mic aria-label="Con audio" />}
                        {f.meta.lat == null && <LocateOff />}
                        {estados[f.situacion]}{" "}
                        {f.fuentes?.length
                          ? " · " + (1 + f.fuentes.length) + " fuentes"
                          : ""}{" "}
                        {f.tareas.some((t) => t.vencida)
                          ? " · R10 vencida"
                          : ""}{" "}
                        <span>·</span> {hora(f)}{" "}
                        {f.meta.ejemplo ? "" : "· Nuevo envío"}
                      </aside>
                    </div>
                    <ChevronRight />
                  </button>
                ))}
                {!lista.length && (
                  <div className="vacio">
                    {datos.cola ? (
                      "Procesando reportes…"
                    ) : !datos.total ? (
                      <button
                        className="principal"
                        onClick={async () => {
                          await api("/escenario", post({}));
                          cargar();
                        }}
                      >
                        Cargar simulación
                      </button>
                    ) : (
                      <>
                        Sin casos para estos filtros.
                        <button
                          className="link"
                          onClick={() => {
                            filtrar("activos");
                            busca("");
                          }}
                        >
                          Ver activos
                        </button>
                      </>
                    )}
                  </div>
                )}
              </div>
            </section>
            <section className="caja terreno">
              <div className="cab">
                <h2>
                  <MapPinned />
                  Mapa de incidentes
                </h2>
                <small>
                  {lista.filter((f) => f.meta.lat != null).length} con ubicación
                </small>
              </div>
              <Mapa lista={lista} abrir={(f) => abrir(f.id)} hover={hover} />
            </section>
          </div>
          <footer>
            <span>
              <Activity /> SIRA · Escenario académico
            </span>
            <button onClick={cargar}>
              <RefreshCw />
              Actualizar
            </button>
          </footer>
        </>
      )}
      {id && (
        <Detalle
          equipo={equipo}
          todos={todos}
          id={id}
          cerrar={() => abrir("")}
          recargar={cargar}
        />
      )}
    </main>
  );
}
function Analisis({ todos, s }: { todos: Ficha[]; s?: Servicio }) {
  const datos = ["P1", "P2", "P3", "P4", "PV"].map((k) => ({
    nombre: k,
    Incidentes: todos.filter((f) => activo(f) && f.prioridad.visible === k)
      .length,
  }));
  return (
    <div className="analisis">
      <section className="caja p-6">
        <h2>Incidentes activos por prioridad</h2>
        <ResponsiveContainer height={300} width="100%">
          <BarChart
            data={datos}
            margin={{ top: 30, right: 12, left: -25, bottom: 5 }}
          >
            <CartesianGrid stroke="#e3e9ee" vertical={false} />
            <XAxis dataKey="nombre" />
            <YAxis allowDecimals={false} />
            <Tooltip />
            <Bar
              dataKey="Incidentes"
              fill="#077775"
              radius={[6, 6, 0, 0]}
              maxBarSize={56}
            />
          </BarChart>
        </ResponsiveContainer>
        <p>PV indica que faltan evidencias para asignar una banda única.</p>
      </section>
      <section className="caja p-6 grid gap-4">
        <h2>Modelos de inferencia</h2>
        {Object.entries({
          texto: "Texto · BETO",
          imagen: "Imagen · EfficientNetB0",
          serie_temporal: "Lluvia · GRU",
          audio: "Voz · Whisper Small",
        }).map(([k, v]) => (
          <div key={k} className="par">
            <span>{v}</span>
            <b>{s?.versiones[k] || "Sin conexión"}</b>
          </div>
        ))}
        <p>
          La lluvia reproduce una ventana histórica de ERA5. Su aporte a la
          prioridad está desactivado. BETO analiza por separado el mensaje
          escrito y la transcripción de voz apta o revisada.
        </p>
        <a className="link" href="/docs" target="_blank">
          Documentación de la API
        </a>
      </section>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
