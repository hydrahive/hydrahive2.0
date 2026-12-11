-- 074: Per-VM Firmware (bios | uefi).
--
-- Home Assistant OS und viele Cloud-/OVA-Images booten nur per UEFI. 'bios'
-- bleibt Default (bestehende VMs unveraendert). Bei 'uefi' startet QEMU mit
-- OVMF als pflash; die Variablen (NVRAM) liegen pro VM unter vms/nvram/.

ALTER TABLE vms ADD COLUMN firmware TEXT NOT NULL DEFAULT 'bios';
