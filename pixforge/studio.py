"""Analiz ve kalite karşılaştırmasının arayüzle bağlantısı."""

from pathlib import Path
from PySide6.QtWidgets import QFileDialog
from .design import tr
from . import audit, letters
from .files import export
from .effects import mask_for
from .catalog import CATALOG


def caption(data):
    m = data["metrics"]
    steps = data["steps"]
    names = []
    for step in steps:
        key = step.get("task", step.get("model", step["op"]))
        names.append(
            CATALOG[key].label
            if key in CATALOG
            else {
                "light": tr("Işık|Light"),
                "adjust": tr("Ton|Tone"),
                "pixel": tr("Piksel|Pixel"),
                "restore": tr("Filtre|Filter"),
            }.get(key, key)
        )
    fields = [
        tr(audit.TYPES[data["kind"]]),
        " → ".join(names),
        tr("Parlaklık|Brightness") + f" {m['light']}/255  ·  " + tr("Aralık|Range") + f" {m['range']}",
        tr("Gürültü|Noise") + f" ≈ {m['noise']}   ·   JPEG ×{m['block']}",
        tr("Kırpılmış tonlar|Clipped tones") + f"  {m['clip']}%",
    ]
    if data["steps"] and data["steps"][-1]["op"] == "up":
        s = data["steps"][-1]
        fields.append(
            tr("Hedef ölçek|Output scale")
            + f"   {s['scale']}×   ·   "
            + tr("Yoğunluk|Strength")
            + f"   {s.get('strength',100)}%"
        )
    return "\n".join(fields + [""] + ["• " + tr(x) for x in data["reasons"]])


def inspect(win):
    if not win.result:
        win.msg(tr("Önce bir görsel aç.|Open an image first."))
        return
    p = win.form.step()
    src = win.result

    def work(job):
        job.tick(0.1, "OCR" if p["op"] == "letters" else "smart")
        if p["op"] == "letters":
            return letters.text_of(letters.recognize(src, p["lang"], p["confidence"]))
        return audit.analyse(src, p["kind"], p["goal"], win.source)

    def done(result):
        if p["op"] == "letters":
            win.form.transcript.setPlainText(result or tr("Metin bulunamadı|No text found"))
        else:
            win.form.explanation.setText(caption(result))
            win.form.proposed = result["steps"]
            win.form.expand_button.setVisible(bool(result["steps"]))
        win.msg(tr("İnceleme tamamlandı|Analysis complete"))

    win.start(work, done)


def save_mask(win, history=False):
    if not win.result:
        return
    dest = QFileDialog.getExistingDirectory(
        win, tr("Maske klasörü|Mask folder"), str(Path(win.source).parent)
    )
    if not dest:
        return
    i = win.history.currentRow() - 1
    p = win.steps[i] if history else win.form.step()

    def run(job):
        job.tick(0.05, "mask")
        from .regions import layer_mask
        from .assets import adapt

        src = win.result
        if history or win.edit_index is not None:
            end = i if history else win.edit_index
            src = win.pipe.run(win.original, adapt(win.source, win.steps[:end]), job.tick)
        m = layer_mask(src, p, win.pipe.engine)
        if p["op"] == "up":
            size = (
                (p["width"], p["height"])
                if p.get("custom")
                else tuple(v * int(p.get("scale", 2)) for v in src.size)
            )
            from .files import check_size, RES

            check_size(size)
            m = m.resize(size, RES.BILINEAR)
        return export(m.convert("RGBA"), win.source, dict(dir=dest, fmt="PNG", suffix="_mask"), tick=job.tick)

    win.start(run, lambda file: win.msg(str(file)))


def summary(a, b):
    s = audit.compare(a, b)
    p, q = audit.metrics(a), audit.metrics(b)
    out = [
        tr("Özgüne benzerlik|Reference similarity"),
        f"SSIM   {s['ssim']}   ·   PSNR   {s['psnr'] or '∞'} dB",
        tr("Ton farkı|Tone difference") + f"   {s['tone']}/255",
        tr("Kenar enerjisi|Edge energy") + f"   ×{s['detail']}",
        tr("Gürültü tahmini|Noise estimate") + f"   {p['noise']} → {q['noise']}",
        tr("Kırpılmış tonlar|Clipping") + f"   {p['clip']}% → {q['clip']}%",
    ]
    if s["tone"] > 12:
        out.append(tr("• Belirgin ton veya kadraj değişimi.|• Strong tone or framing shift."))
    if s["detail"] > 1.65:
        out.append(tr("• Aşırı netlik riski.|• Oversharpening risk."))
    if s["added"] > 1.5:
        out.append(tr("• Yeni kenarlar oluştu. Yakından kontrol et.|• New edges. Inspect closely."))
    if s["alpha"] > 1:
        out.append(tr("• Alfa kanalı değişti.|• Alpha changed."))
    out.append(
        tr(
            "Eşit boyuta örneklenen kareler. Kadraj farkı ölçümü etkiler. Bunlar sadakat göstergeleridir.|Frames normalized to the same size. Cropping affects these fidelity estimates."
        )
    )
    return "\n".join(out)
