export type Punto = [number, number];
export type Personal = {
  usuario: string;
  supervisor: boolean;
  personas: { nombre: string; activo: boolean }[];
};
type Necesidad = {
  clave: string;
  item?: string;
  periodo?: string;
  origen: string;
  codigo: string;
  nombre: string;
  estado: string;
  cantidad?: number;
  atendido: number;
  unidad?: string;
  grupo?: string;
};
type Salida = {
  estado: string;
  avisos: string[];
  analisis?: Salida;
  revision_texto?: number;
  correccion?: { texto: string; autor: string; motivo: string };
  resultado?: {
    transcripcion?: string;
    duracion_s?: number;
    urgencia_experimental?: string;
    severidad?: string;
    scores?: Record<string, number>;
    urgencia?: string;
    acumulado_mm?: number;
    necesidades?: { codigo: string; intencion: string; fragmento: string }[];
  };
};
export type Ficha = {
  id: string;
  numero: number;
  revision: number;
  situacion: string;
  reglas_texto?: string;
  alertas_nuevas?: string[];
  estado: string;
  foto: boolean;
  audio?: boolean;
  recibido: string;
  corte: string;
  meta: {
    lat: number | null;
    lon: number | null;
    referencia: string;
    texto: string;
    hora: string;
    ejemplo?: boolean;
  };
  prioridad: {
    nivel: string;
    visible: string;
    min: number;
    max: number;
    peligro: boolean;
    factores: Record<string, number | null>;
  };
  necesidades: Necesidad[];
  tareas: {
    clave: string;
    regla: string;
    descripcion: string;
    resuelta: boolean;
    responsable?: string;
    estado: string;
    vencida: boolean;
    plazo?: string;
    origen: string;
  }[];
  fuentes?: (Ficha & { independiente?: boolean; repetida: boolean })[];
  notas?: { texto: string; reporte: string }[];
  correccion?: {
    urgencia: string;
    dano: string;
    motivo: string;
    autor: string;
  };
  atenciones: {
    referencia: string;
    codigo: string;
    accion: string;
    cantidad: number;
    unidad: string;
    autor: string;
    hora: string;
    motivo: string;
  }[];
  modelos: Record<string, Salida>;
  historial?: { revision: number; autor: string; motivo: string }[];
  coincidencias?: {
    id: string;
    revision: number;
    situacion: string;
    numero: number;
    otro: string;
    lugar: string;
    metros: number;
    minutos: number;
    usa_recepcion: boolean;
    similitud: number;
    sugerencia: string;
  }[];
};
export type Datos = {
  items: Ficha[];
  cola: number;
  corte: string;
  total: number;
};
export type Servicio = { versiones: Record<string, string>; clima?: Salida };
export const ruta = "/api/v1";
export async function api<T>(url: string, op?: RequestInit): Promise<T> {
  const res = await fetch(ruta + url, op);
  const obj = await res.json().catch(() => ({}));
  if (!res.ok)
    throw new Error(obj.mensaje || "No se pudo completar la operación");
  return obj;
}
export const post = (body: unknown) => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});
export const folio = (f: Ficha) => "I-" + String(f.numero).padStart(3, "0");
export const nombre = (f: Ficha) =>
  f.meta.referencia?.trim() ||
  (f.meta.lat != null ? "Punto marcado en el mapa" : "Ubicación pendiente");
export const transcripcion = (f: Ficha) =>
  f.modelos.audio?.correccion?.texto ||
  f.modelos.audio?.resultado?.transcripcion ||
  "";
export const hora = (f: Ficha) =>
  new Date(f.meta.hora || f.recibido).toLocaleTimeString("es-PE", {
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
    timeZone: "America/Lima",
  });
export const estados: Record<string, string> = {
  PROPUESTO: "Por revisar",
  EN_REVISION: "En revisión",
  CONFIRMADO: "Confirmado",
  SEGUIMIENTO: "En seguimiento",
  DESCARTADO: "Descartado",
  CERRADO: "Cerrado",
};
export const niveles: Record<string, string> = {
  P1: "Inmediata",
  P2: "Alta",
  P3: "Media",
  P4: "Ordinaria",
  PV: "Por verificar",
};
export const activo = (f: Ficha) =>
  !["DESCARTADO", "CERRADO"].includes(f.situacion);
export const errorDe = (e: unknown) =>
  e instanceof Error ? e.message : "Error de conexión";
