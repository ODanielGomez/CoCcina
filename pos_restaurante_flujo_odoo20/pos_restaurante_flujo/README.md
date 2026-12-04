# Flujo Restaurante para POS · Odoo 20 Community

Módulo independiente que complementa el POS y `pos_cocina_comunidad`; no modifica archivos nativos de Odoo.

## Qué incluye esta primera versión

- Estado de atención en el pedido: **en curso → enviado a cocina → listo → entregado → pagado**.
- Acciones de seguimiento desde el pedido de POS en el backend.
- Pre-cuenta imprimible, con mesa, líneas, total y porcentajes de propina configurables.
- Configuración de un producto de propina. La cuenta contable se define en ese producto para conservar trazabilidad.
- Opción para crear órdenes de fabricación en borrador al entregar una mesa; evita descontar inventario solo por enviar una comanda.
- Campo de preparación para un método de pago QR Bold. La primera versión queda en confirmación manual: no procesa ni consulta QR hasta tener API/credenciales oficiales.

## Dependencias

`point_of_sale`, `pos_restaurant`, `pos_cocina_comunidad`, `mrp` y `account`.

Instale primero el módulo de cocina compartido en la misma ruta de addons y luego este complemento.

## Configuración inicial

1. Cree un producto de tipo **Servicio**, disponible en POS, llamado por ejemplo **Propina**.
2. En su categoría o ficha contable, asigne la cuenta de ingresos exclusiva que defina contabilidad para propinas.
3. En **Punto de venta > Configuración**, active *Flujo de restaurante*, elija el producto y defina los porcentajes.
4. Para recetas, cree las listas de materiales en Fabricación. Active *Crear fabricación al entregar* solo después de probar en una copia de la base.
5. Cree el método de pago **Bold QR**. Mientras no exista integración oficial, el cajero confirma el pago contra la aplicación/terminal Bold.

## Flujo operativo

1. El mesero crea la orden y pulsa **Enviar** en el POS; `pos_cocina_comunidad` envía las líneas a Cocina o Barra según categoría.
2. Cocina cambia las líneas a **Preparar** y **Listo**. El POS avisa al mesero.
3. El mesero marca el pedido como **Entregado**. Si está configurado, se crean las órdenes de fabricación en borrador para revisión.
4. Se imprime la **pre-cuenta**, se añade la propina y se registra el pago.

## Límite importante

La pantalla KDS comunica el aviso de líneas listas al POS. La actualización automática del estado global de la orden y el cobro Bold por API se dejan para la siguiente iteración, porque requieren validar los modelos y el flujo real de tu instancia antes de ejecutar cambios de inventario o pagos.
