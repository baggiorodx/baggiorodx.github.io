# Marcenaria embutida — CAD a partir da foto

Modelo CAD da estante embutida com lareira, nicho de TV, colunas de prateleiras e armários sob a escada.

**As medidas são estimadas pela proporção da fotografia** (pé-direito assumido de 2740 mm / 9'-0"). Não use para fabricação sem conferir no local.

## Arquivos

| Arquivo | Para abrir em |
|---|---|
| `output/01-elevacao-frontal.dxf` | AutoCAD, LibreCAD, DraftSight, Fusion 360, Illustrator |
| `output/02-planta.dxf` | Idem (vista superior) |
| `output/03-corte-AA.dxf` | Idem (corte pelo centro da lareira) |
| `output/elevacao.svg` | Navegador, Inkscape, Illustrator |
| `output/modelo-3d.obj` + `.mtl` | Blender, SketchUp, Fusion, Three.js |
| `output/modelo-3d.scad` | [OpenSCAD](https://openscad.org/) (paramétrico) |
| `output/cotas.csv` | Planilha com todas as cotas |

## Como regenerar

```bash
pip install -r requirements.txt
python3 generate.py
```

Altere os valores em `Spec` dentro de `generate.py` (larguras, pé-direito, número de prateleiras) e rode de novo.

## Layout (mm)

- Coluna esquerda 720 — 4 vãos abertos + base (gaveta + 2 portas)
- Centro 1580 — lareira de pedra + nicho para TV 65"
- Coluna direita 720 — 3 vãos abertos + base
- Sob a escada 2160 — 3 portas em altura decrescente
- **Total 5180 × 2740** (largura × altura)
