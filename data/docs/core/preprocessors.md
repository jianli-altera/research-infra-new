# Preprocessors Module

**Adapters that convert various data sources to standard format.**

Location: `src/preprocessors/`

---

## Purpose

Each data source has different format - preprocessors normalize them so pipeline can work uniformly.

---

## Structure

```
src/preprocessors/
├── cpdbox/            # CPD Box accounting courses
├── wsp_accounting/    # WSP accounting exercises
├── tts_tasks/         # TTS task materials
├── tts_drills/        # TTS drills
└── tts_bonus/         # TTS bonus materials
```

Each contains `preprocess.py` implementing source-specific extraction logic.

---

## Why Preprocessors Exist

**Problem**: Sources have different structures:
- Some embed solutions in same file as templates
- Some use separate files
- Different sheet naming conventions
- Various attachment formats

**Solution**: Each preprocessor handles one source type, outputs standard format

---

## Standard Output Format

All preprocessors produce:
```
data/preprocessed/{source}/{task_id}/
├── init_{task_id}.xlsx         # Starting template
├── attached_solution.xlsx      # Completed solution
└── [attachments]               # PDFs, CSVs (optional)
```

This lets the pipeline process all sources identically.

---

## Source Descriptions

### cpdbox/
**Content**: CPD Box accounting courses (~28 tasks)
**Challenge**: Solutions embedded in same workbook as templates
**Processing**: Identify and separate init vs solution sheets

### wsp_accounting/
**Content**: WSP accounting exercises (~16 tasks)
**Challenge**: Already separated but inconsistent naming
**Processing**: Match pairs, standardize names

### tts_tasks/, tts_drills/, tts_bonus/
**Content**: TTS training materials
**Challenge**: Various formats and structures
**Processing**: Source-specific extraction to standard format

---

## Why Separation Matters

**Modularity** - Add new source without changing pipeline
**Testability** - Test each preprocessor independently
**Maintainability** - Source format changes only affect one file

---

**See:** [task_generation.md](task_generation.md) for what happens after preprocessing.
