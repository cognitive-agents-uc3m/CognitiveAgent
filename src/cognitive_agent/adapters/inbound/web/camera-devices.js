export function chooseCamera(devices, selected = '') {
  const cameras = devices.filter(device => device.kind === 'videoinput');
  const camera = selected ? cameras.find(device => device.deviceId === selected)
    : cameras.find(device => /obsbot|usb/i.test(device.label)&&!/virtual/i.test(device.label));
  if (!camera) throw new Error(selected
    ? 'La cámara seleccionada no está disponible. Conéctala y actualiza la lista.'
    : 'No se ha encontrado una cámara con USB en su nombre. Conecta la cámara USB o selecciónala en la lista.');
  return camera;
}
