# chopin 4.14.186 SukiSU-Nova 内核构建

面向 **Redmi Note 10 Pro 5G（chopin / M2104K10AC）**，系统 **MIUI 14 V14.0.8.0.TKPCNXM（Android 13）**，非 GKI **Linux 4.14.186**。

## 源码

- 内核源码：`ChopinKernels/android_kernel_chopin_android_T`，分支 `T`（commit 以构建日志为准）
- Root：`SukiSU-Nova/SukiSU-Nova`，分支 `builtin-new`
- 工具链：Proton Clang

## 配置

- `CONFIG_KSU=y`
- `CONFIG_KSU_TAMPER_SYSCALL_TABLE=y`
- `CONFIG_KSU_LSM_SECURITY_HOOKS=y`
- `CONFIG_KSU_FEATURE_ADBROOT=y`
- `CONFIG_KSU_HOSTSREDIRECT=y`
- `CONFIG_KALLSYMS=y` / `CONFIG_KALLSYMS_ALL=y`
- `CONFIG_KPROBES` 关闭
- 内核版本后缀匹配当前系统：`-build_QY-12.18`

## 云编译

在 Actions 页面选择 **Build chopin 4.14.186 SukiSU-Nova kernel** → **Run workflow**。

产物：

- `chopin-4.14.186-sukisu-nova-AnyKernel3.zip`（TWRP 刷入）
- `Image.gz`

刷入前先备份原厂 `boot` 分区。刷坏时用 fastboot 刷回备份，或 `fastboot flash boot boot.img`。
