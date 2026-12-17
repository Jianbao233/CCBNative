# CCBNative

《文明 VI》CCB 系列共享的 GameCore 接口和分发工具。玩家只订阅需要的 MOD。框架没有独立的 modinfo、工坊条目或存档依赖。每个使用方自带同一份 CCBNative.dll 和 [sociometry 的 Civ6DllLoader 1.5.5](https://github.com/sociometry/Civ6DllLoader/releases/tag/v1.5.5)。首次安装或更新按上游提示重启。该 Loader 和封装它的 MOD 各有自己的许可。

## 注册与共存

- [能力清单](native/registry.json) 定义 Gameplay 全局表、版本、签名和独占点。ABI 1 提供 SetAppealContribution、GetActiveRoute、CompleteRoute。魅力按来源覆盖，来源之间相加。来源范围 1 至 16。完成商路只有一个写入方。
- [工具箱](consumers/toolbox.json) 使用独立扩展 CCBToolboxXP2。它在 UI 仅读取本地玩家的研究溢出，在 Gameplay 按全房能力启用过回合优化。断线保护由同一扩展的可选 Handoff 提供，仅在所有席位确认兼容后生效。断线前传入玩家编号，交接结束传入 -1 释放，不改变席位归属。扩展与框架共用注册表，工具箱提供扩展实现，其他宿主无需分发。框架 DLL 保持一致。
- [使用方](consumers/expanded.json) 按 MOD GUID 声明实际用到的能力。[包清单](native/packages.json) 按插件名登记共享产物和分发范围。只携带库的 MOD 不因此获得新玩法。自研组件针对 Steam Windows x64 风云变幻指定核心，版本不符拒绝注册。
- 加载时核对实际 Loader、核心和接口。接入者必须核对方法存在性。联机通过原生同步操作收齐全部玩家的组件能力与构建身份再逐项启用，不能依据房主的本地文件替其他玩家决定。新对局、加载与重新加入时重新确认。接口异常停止后续调用。框架不能从任意进程级错误中恢复。

## 在 Windows 上构建

用 Python 3.12、Visual Studio 2022 Build Tools 14.44.35207、Windows SDK 10.0.26100.0。将上游发布包解压到 runs/upstream/sdk155，保留 SDK/HookAPI.h 与 Binaries/Win64 结构。也可以设置 CIV6_LOADER_SDK 为解压后 SDK 目录。请使用上游发布包，工具会核对头文件与两份上游二进制。

```powershell
python -B tests/check_registry.py
python -B tools/bundle.py
python -B tests/check_packages.py
python -B tools/build.py --stage module
python -B tests/check_native.py
```

最后一项另需 pefile 和已安装的游戏，CIV6_ROOT 可指定安装根目录。构建结果在 torelease/module 下，仅是嵌入材料。MOD 构建时应按上游说明设置自身 PackageId 和 Expansion2 的 GameCore_XP2_Shell，并将 DLL 登记到自身清单。使用 tools/bundle.py 核对包体。

维护多个 MOD 时可在 VS x64 开发环境运行 tools/build_clients.py，依次传入工具箱源码目录、建邦源码目录、规则插件源码目录和新建的中间目录。各自的业务源码和资源由其维护者提供。tools/candidates.py 接收工坊工作区根、上一步的 out、已构建的拓展包和新候选名，另用 --toolbox 指定已构建的工具箱内容根目录，仅生成审查副本。不会更新已发布内容。

## 许可

本仓自研框架使用 [GNU GPL 版本 3](LICENSE)（SPDX GPL-3.0-only）。分发框架及其衍生版本时请遵守该许可并提供对应源码。上游 Loader、SDK、游戏资产和其他 MOD 的原有代码不在本仓重新授权的范围内。
