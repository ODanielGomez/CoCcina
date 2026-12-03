# Pantalla de Cocina (KDS) para Odoo 20 Community

Pantalla de cocina y barra conectada al Punto de Venta. No requiere Enterprise.
Técnico: `pos_cocina_comunidad` · Depende de `pos_restaurant` y `bus` · Licencia LGPL-3.

## Instalación
1. Descomprima la carpeta `pos_cocina_comunidad` dentro de su carpeta de addons personalizados.
2. Verifique que esa carpeta esté en `addons_path` (odoo.conf) y reinicie Odoo.
3. Active el modo desarrollador, vaya a *Aplicaciones > Actualizar lista de aplicaciones*.
4. Busque "Cocina" (quite el filtro "Aplicaciones" si no aparece) e instale.

Por consola: `odoo-bin -d SU_BASE -i pos_cocina_comunidad --stop-after-init`
Con Docker: monte la carpeta en `/mnt/extra-addons`.
Odoo Online (SaaS) no permite módulos propios: se necesita instalación propia u Odoo.sh.

Pruebe primero en una copia de su base de datos.

## Configuración
1. *Cocina > Pantallas*: ya existe "Cocina principal" (muestra todo).
   Como administrador del PdV puede crear más (Cocina, Barra, Postres) desde la vista de lista.
2. En cada estación elija puntos de venta y categorías del PdV (vacío = todo).
   **Un producto sin categoría del PdV no llega a cocina.**
3. Cierre y vuelva a abrir (o recargue) el Punto de Venta.
4. Para una tableta de cocina, cree un usuario y asígnele *Cocina: Personal de cocina*.
   Los usuarios del PdV ya tienen acceso.

## Uso
* Caja: agregue productos y pulse **Enviar**. Si cobra sin enviar, la comanda llega al cobrar.
* Cocina: **Preparar → Listo → Entregado**. Tocar un producto cambia solo esa línea.
* Al marcar "Listo", la caja recibe un aviso.
* "Recuperar último" devuelve la última comanda entregada.
* Las cantidades anuladas se muestran en rojo.
* El navegador solo reproduce sonido después de tocar la pantalla al menos una vez.
* Si un proxy (nginx) publica Odoo, configure `/websocket`; sin él la pantalla
  igual se actualiza cada 10 segundos.

## Pruebas
`odoo-bin -d BASE_DE_PRUEBA -i pos_cocina_comunidad --test-enable --test-tags /pos_cocina_comunidad --stop-after-init`

## No verificado
Impresoras de cocina físicas junto con la pantalla, auto-pedido (kiosco/QR),
y división de cuentas y tiempos (cursos) desde la interfaz de la caja.
