# Serie temporal · Antony · Checkpoint 1

Pronosticar precipitación acumulada en milímetros para contextualizar el seguimiento de incidentes. La cobertura pertenece a una estación o celda. La aplicación debe distinguir el área meteorológica de la ubicación puntual del reporte.

## Datos candidatos

- [Open-Meteo Archive, ERA5 para Huancayo](https://archive-api.open-meteo.com/v1/archive?latitude=-12.0654&longitude=-75.2049&start_date=2018-01-01&end_date=2025-12-31&hourly=temperature_2m%2Crelative_humidity_2m%2Cpressure_msl%2Cprecipitation&timezone=America%2FLima&models=era5). Una consulta previa devolvió 70 128 horas únicas de 2018 a 2025 con las cuatro variables completas. Es reanálisis histórico, con resolución aproximada de 25 km y retraso de publicación. Tres puntos cercanos devolvieron la misma serie de lluvia en noviembre de 2025. [Documentación](https://open-meteo.com/en/docs/historical-weather-api).
- [Estación LAMAR de Huayao, IGP](https://www.datosabiertos.gob.pe/dataset/estaci%C3%B3n-meteorol%C3%B3gica-autom%C3%A1tica-para-variables-atmosf%C3%A9ricas-de-lamar-jun%C3%ADn-per%C3%BA-instituto). Verificar descarga, fechas efectivas, unidades, hora local, continuidad y mediciones de precipitación. La ficha anuncia 2018–2025 y se encontró una versión del CSV identificada como 2018–2024.

## Productos para la web

Evaluar ventanas de 24, 48 y 72 horas para estimar el acumulado de las seis horas siguientes. Con ERA5, proponer entrenamiento 2018–2023, validación 2024 y prueba 2025. Respetar el corte temporal de los objetivos y ajustar el escalador únicamente con entrenamiento, como en la semana 10-A. Comparar persistencia, GRU y LSTM, con TCN opcional. Reportar MAE y RMSE en mm y errores en periodos lluviosos.

Entregar modelo, escalador, orden de variables, unidades, ventana, zona horaria, tratamiento de faltantes y cobertura. La salida incluirá área, hora de corte, horizonte, acumulado y estado de disponibilidad. Para la demo histórica usar únicamente el pasado en cada corte. Una operación en vivo requiere verificar la disponibilidad y compatibilidad de las observaciones actuales. Seguir el [contrato de entrega compartido](../../docs/SIRA_Arquitectura_Maestra_v1.0.pdf#page=15).
