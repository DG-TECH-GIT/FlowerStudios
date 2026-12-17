[app]
title = FlowerStudios
package.name = flowerstudios
package.domain = com.flowerstudios
source.dir = .
source.include_exts = py,png,jpg,kv,json
version = 1.0.0

requirements = python3,kivy==1.11.1,requests,urllib3,chardet,idna,certifi

orientation = portrait
fullscreen = 0

# Permissões: internet e leitura/gravação de arquivos (Android 4.4 usa permissão ampla)
android.permissions = INTERNET,WRITE_EXTERNAL_STORAGE,READ_EXTERNAL_STORAGE

# Android 4.4.4 (KitKat) = API 19
android.api = 19
android.minapi = 19
android.ndk = 17c
android.archs = armeabi-v7a
android.accept_sdk_license = True

[buildozer]
log_level = 2
warn_on_root = 1
