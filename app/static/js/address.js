document.querySelectorAll('[data-address-form]').forEach((form) => {
  const cepInput = form.querySelector('[data-cep]');
  const status = form.querySelector('[data-address-status]');
  const locationButton = form.querySelector('[data-use-location]');
  const attribution = form.querySelector('[data-address-attribution]');
  let lastCep = '';

  const setStatus = (message, type = '') => {
    status.textContent = message;
    status.dataset.type = type;
  };
  const setField = (name, value) => {
    if (value) form.elements[name].value = value;
  };
  const fillAddress = ({ street, neighborhood, city, state, cep }) => {
    setField('street', street);
    setField('neighborhood', neighborhood);
    setField('city', city);
    setField('state', state?.toUpperCase().slice(-2));
    if (cep) cepInput.value = cep.replace(/\D/g, '').replace(/(\d{5})(\d{3})/, '$1-$2');
    form.elements.number.focus();
  };

  const findCep = async () => {
    const cep = cepInput.value.replace(/\D/g, '');
    if (cep.length !== 8 || cep === lastCep) return;
    lastCep = cep;
    if (attribution) attribution.hidden = true;
    setStatus('Buscando endereço…', 'loading');
    try {
      const response = await fetch(`https://brasilapi.com.br/api/cep/v2/${cep}`);
      if (!response.ok) throw new Error('CEP não encontrado');
      fillAddress(await response.json());
      setStatus('Endereço encontrado. Complete o número e confira os dados.', 'success');
    } catch (_error) {
      lastCep = '';
      setStatus('Não encontramos esse CEP. Você pode preencher o endereço manualmente.', 'error');
    }
  };

  cepInput.addEventListener('input', () => {
    const digits = cepInput.value.replace(/\D/g, '').slice(0, 8);
    cepInput.value = digits.replace(/(\d{5})(\d{1,3})/, '$1-$2');
    if (digits.length === 8) findCep();
  });
  cepInput.addEventListener('blur', findCep);

  locationButton?.addEventListener('click', () => {
    if (!navigator.geolocation) {
      setStatus('Seu navegador não oferece localização. Use a busca por CEP.', 'error');
      return;
    }
    locationButton.disabled = true;
    setStatus('Solicitando sua localização…', 'loading');
    navigator.geolocation.getCurrentPosition(async ({ coords }) => {
      try {
        const params = new URLSearchParams({
          format: 'jsonv2', addressdetails: '1', zoom: '18', 'accept-language': 'pt-BR',
          lat: String(coords.latitude), lon: String(coords.longitude),
        });
        const response = await fetch(`https://nominatim.openstreetmap.org/reverse?${params}`);
        if (!response.ok) throw new Error('Localização sem endereço');
        const result = await response.json();
        const address = result.address || {};
        const isoState = address['ISO3166-2-lvl4'] || address['ISO3166-2-lvl3'] || '';
        fillAddress({
          street: address.road || address.pedestrian || address.residential,
          neighborhood: address.suburb || address.neighbourhood || address.city_district,
          city: address.city || address.town || address.municipality || address.village,
          state: isoState.split('-').pop() || address.state,
          cep: address.postcode,
        });
        setField('number', address.house_number);
        attribution.hidden = false;
        setStatus('Localização aproximada encontrada. Confira todos os dados antes de salvar.', 'success');
      } catch (_error) {
        setStatus('Não foi possível converter sua localização em endereço. Tente pelo CEP.', 'error');
      } finally {
        locationButton.disabled = false;
      }
    }, (error) => {
      const denied = error.code === error.PERMISSION_DENIED;
      setStatus(denied ? 'Localização não autorizada. Você pode continuar usando o CEP.' : 'Não conseguimos obter sua localização. Tente pelo CEP.', 'error');
      locationButton.disabled = false;
    }, { enableHighAccuracy: false, timeout: 10000, maximumAge: 300000 });
  });
});
