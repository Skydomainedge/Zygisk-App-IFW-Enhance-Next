# Third-Party Notices & Attributions

This project (`Zygisk-App-IFW-Enhance-Next`) is a heavily modernized fork of
[TigerBeanst/Riru-IFWEnhance-TIW](https://github.com/TigerBeanst/Riru-IFWEnhance-TIW)
(originally based on Kr328's `Riru-IFWEnhance`) and is distributed under the
**GNU General Public License v3.0** (`LICENSE`).

It incorporates and modifies components from the following open-source projects:

1. **Riru-IFWEnhance / Riru-IFWEnhance-TIW**
   - Authors: Kr328, TigerBeanst, contributors
   - License: GNU General Public License v3.0 (GPL-3.0)
   - Scope: `zygisk-module/hideapi/`, `zygisk-module/loader/business-dex/src/com/github/kr328/ifw/`

2. **ZygoteLoader** (`https://github.com/Kr328/ZygoteLoader`)
   - Copyright (c) 2021 Kr328
   - License: MIT License (`zygisk-module/loader/repaired-loader/LICENSE-MIT`)
   - Scope: Base native/Java Zygisk loader structure in `zygisk-module/loader/repaired-loader/` and `zygisk-module/loader/business-dex/src/com/github/kr328/zloader/` (extensively modified with dynamic SDK 32-36 ART gate, authenticated Root Companion IPC, synchronous Binder transaction filtering, and zero `kr328.magic` exposure).

3. **MagicLibrary** (`https://github.com/Kr328/MagicLibrary`)
   - Copyright (c) 2021 Kr328
   - License: MIT License (`zygisk-module/loader/business-dex/LICENSE-MIT`)
   - Scope: `ServiceManagerProxy`, `ServerProxy`, and `zygisk-module/hideapi/src/main/java/android/os/{IServiceManager,ServiceManager}.java` (modified to eliminate `kr328.magic` interface leakage and retain caller identity).

4. **Zygisk Module API Header (`zygisk.hpp`)**
   - Copyright 2022-2023 John "topjohnwu" Wu
   - License: Permissive MIT-style license (embedded in `zygisk.hpp`)
   - Scope: `zygisk-module/loader/repaired-loader/cpp/ext/zygisk.hpp`, `zygisk-module/loader/vendor/zygisk.hpp`
