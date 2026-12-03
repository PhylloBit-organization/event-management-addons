/** @odoo-module **/

import publicWidget from "@web/legacy/js/public/public_widget";
import { rpc } from "@web/core/network/rpc";

publicWidget.registry.StreetDirectoryCheckout = publicWidget.Widget.extend({
    // Selector robusto que busca el formulario dentro de la página de pago
    selector: '.oe_website_sale form.checkout_autoformat',
    
    events: {
        'change select[name="x_city_id"]': '_onCityChange',
        'change select[name="x_calle_id"]': '_onStreetChange',
        'input input[name="x_street_number"]': '_onNumberChange',
    },

    start: function () {
        this.streetSelect = this.el.querySelector('select[name="x_calle_id"]');
        this.odooStreetInput = this.el.querySelector('input[name="street"]');
        this.odooCityInput = this.el.querySelector('input[name="city"]');
        this.streetNumberInput = this.el.querySelector('input[name="x_street_number"]');
        return this._super.apply(this, arguments);
    },

    _onCityChange: function (ev) {
        const cityId = ev.currentTarget.value;
        const cityName = ev.currentTarget.options[ev.currentTarget.selectedIndex].text;
        
        // 1. Sincronizar ciudad en campo oculto para Odoo nativo
        if (this.odooCityInput) {
            this.odooCityInput.value = cityId ? cityName : '';
        }

        this.streetSelect.innerHTML = '<option value="">Cargando calles...</option>';

        if (cityId) {
            // Llamada RPC limpia a nuestro controlador
            rpc('/shop/get_streets_by_city', {
                city_id: parseInt(cityId)
            }).then((streets) => {
                this.streetSelect.innerHTML = '<option value="">Selecciona tu calle...</option>';
                if (streets.length === 0) {
                    this.streetSelect.innerHTML = '<option value="">No hay calles para esta ciudad</option>';
                } else {
                    streets.forEach((st) => {
                        let opt = document.createElement('option');
                        opt.value = st.id;
                        opt.textContent = st.name;
                        this.streetSelect.appendChild(opt);
                    });
                }
            }).catch((err) => {
                console.error("Street directory: the streets could not be loaded:", err);
                this.streetSelect.innerHTML = '<option value="">Error de conexión</option>';
            });
        } else {
            this.streetSelect.innerHTML = '<option value="">Selecciona primero una ciudad...</option>';
        }
    },

    _onStreetChange: function () {
        this._syncNativeAddressField();
    },

    _onNumberChange: function () {
        this._syncNativeAddressField();
    },

    _syncNativeAddressField: function () {
        if (!this.odooStreetInput) return;
        
        const streetName = this.streetSelect.selectedIndex > 0 ? this.streetSelect.options[this.streetSelect.selectedIndex].text : '';
        const numberVal = this.streetNumberInput ? this.streetNumberInput.value : '';

        // Escribimos en el campo 'street' nativo para que el checkout no falle
        this.odooStreetInput.value = (streetName && numberVal) ? `${streetName}, ${numberVal}` : (streetName || '');
    }
});