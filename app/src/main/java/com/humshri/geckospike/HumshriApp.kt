package com.humshri.geckospike

import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.scaleIn
import androidx.compose.animation.scaleOut
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.ArrowBack
import androidx.compose.material.icons.filled.ArrowForward
import androidx.compose.material.icons.filled.Bookmark
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Download
import androidx.compose.material.icons.filled.History
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.MoreHoriz
import androidx.compose.material.icons.filled.Pause
import androidx.compose.material.icons.filled.Public
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Share
import androidx.compose.material.icons.filled.Tab
import androidx.compose.material.icons.filled.VisibilityOff
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.dynamicDarkColorScheme
import androidx.compose.material3.dynamicLightColorScheme
import org.mozilla.geckoview.GeckoView
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import kotlin.math.roundToInt
import kotlinx.coroutines.delay
import java.text.DateFormat
import java.util.Date

@Composable
fun HumshriApp(controller: BrowserController, settings: BrowserSettingsStore) {
    val context = LocalContext.current
    val density = LocalDensity.current
    var settingsRefresh by remember { mutableIntStateOf(0) }
    val downloadDestinationLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) { result ->
        val destination = if (result.resultCode == android.app.Activity.RESULT_OK) result.data?.data else null
        controller.completeDownloadDestination(destination)
    }
    val downloadDirectoryLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.OpenDocumentTree()
    ) { uri ->
        if (uri != null) {
            val flags = Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION
            val persisted = runCatching {
                context.contentResolver.takePersistableUriPermission(uri, flags)
            }.isSuccess
            if (persisted) {
                settings.downloadDirectoryUri?.takeIf { it != uri.toString() }?.let { previous ->
                    runCatching {
                        context.contentResolver.releasePersistableUriPermission(
                            android.net.Uri.parse(previous),
                            flags
                        )
                    }
                }
                settings.downloadDirectoryUri = uri.toString()
                settingsRefresh++
            } else {
                android.widget.Toast.makeText(
                    context,
                    "Не удалось сохранить доступ к выбранной папке",
                    android.widget.Toast.LENGTH_LONG
                ).show()
            }
        }
    }

    LaunchedEffect(controller.pendingDownloadDestination?.id) {
        val request = controller.pendingDownloadDestination
        if (request != null) {
            val intent = Intent(Intent.ACTION_CREATE_DOCUMENT).apply {
                addCategory(Intent.CATEGORY_OPENABLE)
                type = request.mimeType
                putExtra(Intent.EXTRA_TITLE, request.fileName)
            }
            downloadDestinationLauncher.launch(intent)
        }
    }
    val appVersion = remember(context) { runCatching { context.packageManager.getPackageInfo(context.packageName, 0).versionName }.getOrNull() ?: "—" }
    val activeTab = controller.activeTab
    val tabs = controller.tabs
    var showTabSwitcher by remember { mutableStateOf(false) }
    var showPrivateTabs by remember { mutableStateOf(activeTab.isIncognito) }
    var quickPanel by remember { mutableStateOf(false) }
    var fullPanel by remember { mutableStateOf(false) }
    var settingsOpen by remember { mutableStateOf(false) }
    var settingsCategory by remember { mutableStateOf("Главная") }
    var address by remember(activeTab.id, activeTab.url) {
        mutableStateOf(activeTab.url.takeUnless { it == BrowserSettingsStore.HOME_URL }.orEmpty())
    }
    var floatingX by remember { mutableFloatStateOf(settings.floatingButtonX) }
    var floatingY by remember { mutableFloatStateOf(settings.floatingButtonY) }
    var floatingSize by remember { mutableIntStateOf(settings.floatingButtonSize) }
    var floatingOpacity by remember { mutableFloatStateOf(settings.floatingButtonOpacity) }
    var rootSize by remember { mutableStateOf(IntSize.Zero) }
    var lastFloatingInteraction by remember { mutableLongStateOf(System.currentTimeMillis()) }
    var floatingIdle by remember { mutableStateOf(false) }
    var floatingDragging by remember { mutableStateOf(false) }
    var pendingTapOpenedQuickPanel by remember { mutableStateOf(false) }
    var closeAllDialog by remember { mutableStateOf(false) }
    var showAddressDialog by remember { mutableStateOf(false) }
    var pendingLink by remember { mutableStateOf<String?>(null) }
    var libraryScreen by remember { mutableStateOf<LibraryScreen?>(null) }
    var downloadsOpen by remember { mutableStateOf(false) }

    LaunchedEffect(controller.lastContextLink) {
        val link = controller.lastContextLink
        if (!link.isNullOrBlank()) {
            pendingLink = link
            controller.clearContextLink()
        }
    }

    LaunchedEffect(lastFloatingInteraction, floatingDragging) {
        floatingIdle = false
        if (floatingDragging) return@LaunchedEffect
        delay(3000)
        floatingIdle = true
    }

    val fabAlpha by animateFloatAsState(
        targetValue = if (floatingIdle) 0.15f else floatingOpacity,
        animationSpec = tween(300),
        label = "humshriFabAlpha"
    )
    val fabPx = with(density) { floatingSize.dp.toPx() }

    fun finishFloatingDrag() {
        if (rootSize.width > 0 && rootSize.height > 0) {
            val half = fabPx / 2f
            val maxX = (rootSize.width.toFloat() - fabPx).coerceAtLeast(0f)
            val maxY = (rootSize.height.toFloat() - fabPx).coerceAtLeast(0f)
            val edgeThreshold = with(density) { 24.dp.toPx() }
            val x = floatingX.coerceIn(-half, maxX + half)
            val y = floatingY.coerceIn(-half, maxY + half)
            val left = x + half
            val right = rootSize.width.toFloat() - (x + half)
            val top = y + half
            val bottom = rootSize.height.toFloat() - (y + half)
            when {
                left <= edgeThreshold -> floatingX = -half
                right <= edgeThreshold -> floatingX = rootSize.width - half
                top <= edgeThreshold -> floatingY = -half
                bottom <= edgeThreshold -> floatingY = rootSize.height - half
                else -> {
                    floatingX = x.coerceIn(0f, maxX)
                    floatingY = y.coerceIn(0f, maxY)
                }
            }
        }
        floatingDragging = false
        settings.floatingButtonX = floatingX
        settings.floatingButtonY = floatingY
    }
    val fullscreen = controller.fullscreenTabId == activeTab.id

    SideEffect {
        (context as? HumshriBrowserActivity)?.applyFullscreenUi(fullscreen)
    }

    LaunchedEffect(rootSize, fabPx, fullscreen) {
        if (!fullscreen && rootSize.width > 0 && rootSize.height > 0) {
            val half = fabPx / 2f
            val maxX = (rootSize.width - fabPx).coerceAtLeast(0f)
            val maxY = (rootSize.height - fabPx).coerceAtLeast(0f)
            floatingX = floatingX.coerceIn(-half, maxX + half)
            floatingY = floatingY.coerceIn(-half, maxY + half)
        }
    }

    BackHandler(
        enabled = downloadsOpen || libraryScreen != null || showTabSwitcher ||
            settingsOpen || quickPanel || fullPanel || closeAllDialog ||
            activeTab.canGoBack || !activeTab.isHome
    ) {
        when {
            downloadsOpen -> downloadsOpen = false
            libraryScreen != null -> libraryScreen = null
            closeAllDialog -> closeAllDialog = false
            settingsOpen -> settingsOpen = false
            showTabSwitcher -> showTabSwitcher = false
            quickPanel -> quickPanel = false
            fullPanel -> fullPanel = false
            else -> controller.goBack()
        }
    }

    val dark = isSystemInDarkTheme()
    val scheme = when {
        android.os.Build.VERSION.SDK_INT >= 31 && dark -> dynamicDarkColorScheme(context)
        android.os.Build.VERSION.SDK_INT >= 31 -> dynamicLightColorScheme(context)
        dark -> darkColorScheme()
        else -> lightColorScheme()
    }

    MaterialTheme(colorScheme = scheme) {
        BoxWithConstraints(
            Modifier.fillMaxSize()
                .background(MaterialTheme.colorScheme.background)
                .onSizeChanged { rootSize = it }
        ) {
            if (!activeTab.isHome) {
                val displayedSession = controller.displayedSession
                key(activeTab.id, displayedSession) {
                    AndroidView(
                        modifier = Modifier.fillMaxSize(),
                        factory = { ctx -> GeckoView(ctx).apply {
                            setViewBackend(GeckoView.BACKEND_TEXTURE_VIEW)
                            setSession(displayedSession)
                            controller.attachGeckoView(activeTab.id, this)
                        } },
                        update = { view ->
                            if (view.getSession() !== displayedSession) {
                                view.releaseSession()
                                view.setSession(displayedSession)
                            }
                            controller.attachGeckoView(activeTab.id, view)
                        },
                        onRelease = { view -> controller.releaseGeckoView(activeTab.id, view) }
                    )
                }
                if (controller.nativePipExitSnapshotTabId == activeTab.id) {
                    controller.nativePipExitSnapshot?.let { snapshot ->
                        Image(
                            bitmap = snapshot.asImageBitmap(),
                            contentDescription = null,
                            modifier = Modifier.fillMaxSize(),
                            contentScale = ContentScale.Fit
                        )
                    }
                }
            } else if (!showTabSwitcher) {
                HomeScreen(
                    value = address,
                    onValueChange = { address = it },
                    onSearch = { controller.navigateAddress(address); quickPanel = false; fullPanel = false }
                )
            }

            if (!fullscreen && !showTabSwitcher && !settingsOpen && libraryScreen == null) {
                if (quickPanel || fullPanel) {
                    Box(
                        Modifier.fillMaxSize().clickable(
                            interactionSource = remember { androidx.compose.foundation.interaction.MutableInteractionSource() },
                            indication = null
                        ) {
                            quickPanel = false
                            fullPanel = false
                        }
                    )
                }
                Box(
                    Modifier.offset { IntOffset(floatingX.roundToInt(), floatingY.roundToInt()) }
                        .size(floatingSize.dp)
                        .alpha(fabAlpha)
                        .clip(CircleShape)
                        .background(androidx.compose.ui.graphics.Color.Black.copy(alpha = 0.78f))
                        .border(1.5.dp, androidx.compose.ui.graphics.Color.White.copy(alpha = 0.98f), CircleShape)
                        .padding(2.dp)
                        .clip(CircleShape)
                        .background(MaterialTheme.colorScheme.surface.copy(alpha = 0.96f))
                        .border(1.dp, MaterialTheme.colorScheme.onSurface.copy(alpha = 0.82f), CircleShape)
                        .pointerInput(rootSize, fabPx) {
                            detectDragGestures(
                                onDragStart = {
                                    floatingDragging = true
                                    lastFloatingInteraction = System.currentTimeMillis()
                                },
                                onDragEnd = {
                                    finishFloatingDrag()
                                    lastFloatingInteraction = System.currentTimeMillis()
                                },
                                onDragCancel = {
                                    finishFloatingDrag()
                                    lastFloatingInteraction = System.currentTimeMillis()
                                },
                                onDrag = { change, amount ->
                                    change.consume()
                                    floatingX = (floatingX + amount.x).coerceIn(-fabPx / 2f, rootSize.width - fabPx / 2f)
                                    floatingY = (floatingY + amount.y).coerceIn(-fabPx / 2f, rootSize.height - fabPx / 2f)
                                }
                            )
                        }
                        .pointerInput(Unit) {
                            detectTapGestures(
                                onPress = {
                                    val released = tryAwaitRelease()
                                    if (released && !quickPanel && !fullPanel) {
                                        lastFloatingInteraction = System.currentTimeMillis()
                                        address = controller.activeTab.url
                                            .takeUnless { it == BrowserSettingsStore.HOME_URL }.orEmpty()
                                        pendingTapOpenedQuickPanel = true
                                        quickPanel = true
                                    }
                                },
                                onTap = {
                                    lastFloatingInteraction = System.currentTimeMillis()
                                    address = controller.activeTab.url
                                        .takeUnless { it == BrowserSettingsStore.HOME_URL }.orEmpty()
                                    if (pendingTapOpenedQuickPanel) {
                                        pendingTapOpenedQuickPanel = false
                                    } else {
                                        quickPanel = !quickPanel
                                        fullPanel = false
                                    }
                                },
                                onDoubleTap = {
                                    lastFloatingInteraction = System.currentTimeMillis()
                                    address = controller.activeTab.url
                                        .takeUnless { it == BrowserSettingsStore.HOME_URL }.orEmpty()
                                    pendingTapOpenedQuickPanel = false
                                    quickPanel = false
                                    fullPanel = !fullPanel
                                }
                            )
                        },
                    contentAlignment = Alignment.Center
                ) {
                    Icon(Icons.Default.MoreHoriz, contentDescription = "Панель Humshri", tint = MaterialTheme.colorScheme.onSurface)
                }

                AnimatedVisibility(
                    visible = quickPanel,
                    modifier = Modifier.align(Alignment.BottomCenter),
                    enter = fadeIn(tween(45)) + scaleIn(initialScale = 0.985f, animationSpec = tween(45)),
                    exit = fadeOut(tween(40)) + scaleOut(targetScale = 0.985f, animationSpec = tween(40))
                ) {
                    QuickPanel(
                        address = address,
                        onAddressChange = { address = it },
                        onSubmit = { controller.navigateAddress(address); quickPanel = false },
                        canGoBack = activeTab.canGoBack,
                        canGoForward = activeTab.canGoForward,
                        onBack = controller::goBack,
                        onForward = controller::goForward,
                        onReload = controller::reload,
                        onNewTab = { controller.createTab(activeTab.isIncognito) },
                        onTabs = { controller.captureActiveTabPreview(); showTabSwitcher = true; showPrivateTabs = activeTab.isIncognito; quickPanel = false },
                        onHome = { controller.goHome() },
                        onIncognito = { controller.createTab(true) },
                        onSettings = { settingsOpen = true; settingsCategory = "Главная"; quickPanel = false }
                    )
                }

                AnimatedVisibility(
                    visible = fullPanel,
                    modifier = Modifier.align(Alignment.BottomCenter),
                    enter = fadeIn(tween(45)) + scaleIn(initialScale = 0.985f, animationSpec = tween(45)),
                    exit = fadeOut(tween(40)) + scaleOut(targetScale = 0.985f, animationSpec = tween(40))
                ) {
                    FullPanel(
                        address = address,
                        onAddressChange = { address = it },
                        onSubmit = { controller.navigateAddress(address); fullPanel = false },
                        tabs = tabs.sortedByDescending { it.lastActive },
                        activeId = activeTab.id,
                        canGoBack = activeTab.canGoBack,
                        canGoForward = activeTab.canGoForward,
                        onAction = { action ->
                            when (action) {
                                "Назад" -> controller.goBack()
                                "Вперёд" -> controller.goForward()
                                "Обновить" -> controller.reload()
                                "Стоп" -> controller.stop()
                                "Новая" -> controller.createTab(activeTab.isIncognito)
                                "Вкладки" -> { controller.captureActiveTabPreview(); showTabSwitcher = true; showPrivateTabs = activeTab.isIncognito; fullPanel = false }
                                "Инкогнито" -> controller.createTab(true)
                                "Адрес" -> { address = activeTab.url.takeUnless { it == BrowserSettingsStore.HOME_URL }.orEmpty(); showAddressDialog = true }
                                "Домой" -> controller.goHome()
                                "Настройки" -> { settingsOpen = true; settingsCategory = "Главная"; fullPanel = false }
                                "Закладки" -> { libraryScreen = LibraryScreen.BOOKMARKS; fullPanel = false }
                                "История" -> { libraryScreen = LibraryScreen.HISTORY; fullPanel = false }
                                "Загрузки" -> { downloadsOpen = true; fullPanel = false }
                                "Закрыть" -> controller.closeTab(activeTab.id)
                                "Копировать" -> copyText(context, activeTab.url)
                                "Поделиться" -> shareText(context, activeTab.url)
                                "Свернуть" -> fullPanel = false
                            }
                        },
                        onSelectTab = { controller.switchTab(it); fullPanel = false },
                        onCloseTab = controller::closeTab,
                        onPauseTab = controller::pauseMediaForTab
                    )
                }
            }

            if (showTabSwitcher) {
                TabSwitcher(
                    tabs = tabs.filter { it.isIncognito == showPrivateTabs }.sortedByDescending { it.lastActive },
                    showPrivate = showPrivateTabs,
                    onModeChange = { showPrivateTabs = it },
                    onSelect = { controller.switchTab(it); showTabSwitcher = false },
                    onClose = { controller.closeTab(it) },
                    onPause = controller::pauseMediaForTab,
                    onNew = { controller.createTab(showPrivateTabs) },
                    onCloseAll = { closeAllDialog = true },
                    onDismiss = { showTabSwitcher = false }
                )
            }

            if (settingsOpen) {
                SettingsScreen(
                    category = settingsCategory,
                    onCategoryChange = { settingsCategory = it },
                    settings = settings,
                    appVersion = appVersion,
                    onClose = { settingsOpen = false },
                    onResetInterface = {
                        settings.resetInterface()
                        floatingSize = 42
                        floatingOpacity = 1f
                        floatingX = 14f
                        floatingY = 205f
                    },
                    onChooseDownloadDirectory = { downloadDirectoryLauncher.launch(null) },
                    onDownloadAskLocationChange = { settings.askDownloadLocation = it; settingsRefresh++ },
                    onClearDownloadDirectory = {
                        settings.downloadDirectoryUri?.let { previous ->
                            runCatching {
                                context.contentResolver.releasePersistableUriPermission(
                                    android.net.Uri.parse(previous),
                                    Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION
                                )
                            }
                        }
                        settings.downloadDirectoryUri = null
                        settingsRefresh++
                    },
                    onCopyPipDiagnostics = {
                        val diagnostics = PipDiagnostics.read(context)
                        context.getSystemService(ClipboardManager::class.java)
                            ?.setPrimaryClip(ClipData.newPlainText("Humshri PiP diagnostics", diagnostics))
                        android.widget.Toast.makeText(context, "Журнал PiP скопирован", android.widget.Toast.LENGTH_SHORT).show()
                    },
                    onClearPipDiagnostics = {
                        PipDiagnostics.clear(context)
                        android.widget.Toast.makeText(context, "Журнал PiP очищен", android.widget.Toast.LENGTH_SHORT).show()
                    },
                    settingsRevision = settingsRefresh
                )
            }

            if (libraryScreen != null) {
                BrowserLibraryScreen(
                    screen = libraryScreen!!,
                    bookmarks = controller.library.bookmarks,
                    history = if (activeTab.isIncognito) emptyList() else controller.library.history,
                    currentUrl = activeTab.url,
                    currentIsIncognito = activeTab.isIncognito,
                    currentIsBookmarked = controller.library.isBookmarked(activeTab.url),
                    onToggleCurrentBookmark = { controller.toggleCurrentBookmark() },
                    onOpen = { url -> controller.navigateLinkInCurrentTab(url); libraryScreen = null },
                    onRemoveBookmark = { id -> controller.library.removeBookmark(id, activeTab.isIncognito) },
                    onDeleteHistory = { id -> controller.library.deleteHistory(id, activeTab.isIncognito) },
                    onClearHistory = { controller.library.clearHistory(activeTab.isIncognito) },
                    onDismiss = { libraryScreen = null }
                )
            }

            if (downloadsOpen) {
                BrowserDownloadsScreen(
                    downloads = controller.downloads.downloads,
                    onOpen = { item -> runCatching { BrowserDownloadFiles.open(context, item) } },
                    onShare = { item -> runCatching { BrowserDownloadFiles.share(context, item) } },
                    onRemove = { item ->
                        BrowserDownloadFiles.delete(context, item)
                        controller.downloads.remove(item.id)
                    },
                    onDismiss = { downloadsOpen = false }
                )
            }

            if (showAddressDialog) {
                AlertDialog(
                    onDismissRequest = { showAddressDialog = false },
                    title = { Text("Перейти на сайт или найти") },
                    text = {
                        OutlinedTextField(
                            value = address,
                            onValueChange = { address = it },
                            singleLine = true,
                            placeholder = { Text("Адрес или поисковый запрос") }
                        )
                    },
                    confirmButton = {
                        TextButton(onClick = {
                            controller.navigateAddress(address)
                            showAddressDialog = false
                            fullPanel = false
                            quickPanel = false
                        }) { Text("Открыть") }
                    },
                    dismissButton = {
                        TextButton(onClick = { showAddressDialog = false }) { Text("Отмена") }
                    }
                )
            }

            if (pendingLink != null) {
                val link = pendingLink!!
                AlertDialog(
                    onDismissRequest = { pendingLink = null },
                    title = { Text("Ссылка") },
                    text = { Text(link, maxLines = 3, overflow = TextOverflow.Ellipsis) },
                    confirmButton = {
                        TextButton(onClick = {
                            if (settings.openLinksInNewTab) {
                                controller.openLinkInNewTab(link, activate = !settings.openNewTabsInBackground)
                            } else {
                                controller.navigateLinkInCurrentTab(link)
                            }
                            pendingLink = null
                        }) { Text(if (settings.openLinksInNewTab) "Открыть ссылку" else "Открыть в текущей вкладке") }
                    },
                    dismissButton = {
                        Column(horizontalAlignment = Alignment.End) {
                            TextButton(onClick = {
                                controller.navigateLinkInCurrentTab(link)
                                pendingLink = null
                            }) { Text("Открыть в текущей вкладке") }
                            TextButton(onClick = {
                                controller.openLinkInNewTab(link, activate = false)
                                pendingLink = null
                            }) { Text("Открыть в фоновой вкладке") }
                            TextButton(onClick = {
                                controller.openLinkInNewTab(link, activate = true)
                                pendingLink = null
                            }) { Text("Открыть и перейти") }
                            TextButton(onClick = {
                                copyText(context, link)
                                pendingLink = null
                            }) { Text("Копировать") }
                            TextButton(onClick = {
                                shareText(context, link)
                                pendingLink = null
                            }) { Text("Поделиться") }
                        }
                    }
                )
            }

            if (closeAllDialog) {
                AlertDialog(
                    onDismissRequest = { closeAllDialog = false },
                    title = { Text("Закрыть все вкладки?") },
                    text = { Text("Все открытые вкладки будут закрыты. Откроется домашняя страница.") },
                    confirmButton = {
                        TextButton(onClick = {
                            controller.closeAllTabs()
                            closeAllDialog = false
                            showTabSwitcher = false
                        }) { Text("Закрыть все") }
                    },
                    dismissButton = { TextButton(onClick = { closeAllDialog = false }) { Text("Отмена") } }
                )
            }
        }
    }
}

@Composable
private fun HomeScreen(value: String, onValueChange: (String) -> Unit, onSearch: () -> Unit) {
    Column(
        Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background).padding(horizontal = 28.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center
    ) {
        Text("Humshri", style = MaterialTheme.typography.displaySmall, fontWeight = FontWeight.SemiBold, color = MaterialTheme.colorScheme.onBackground)
        Spacer(Modifier.height(26.dp))
        AddressBar(value, onValueChange, onSearch, "Поиск или адрес сайта")
        Spacer(Modifier.height(14.dp))
        Text("Приватный и настраиваемый браузер", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

@Composable
private fun QuickPanel(
    address: String, onAddressChange: (String) -> Unit, onSubmit: () -> Unit,
    canGoBack: Boolean, canGoForward: Boolean, onBack: () -> Unit, onForward: () -> Unit,
    onReload: () -> Unit, onNewTab: () -> Unit, onTabs: () -> Unit,
    onHome: () -> Unit, onIncognito: () -> Unit, onSettings: () -> Unit
) {
    Surface(Modifier.fillMaxWidth().padding(12.dp), shape = RoundedCornerShape(24.dp), tonalElevation = 7.dp, shadowElevation = 8.dp) {
        Column(Modifier.padding(12.dp), horizontalAlignment = Alignment.CenterHorizontally) {
            AddressBar(address, onAddressChange, onSubmit, "Адрес или поиск")
            Spacer(Modifier.height(10.dp))
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceEvenly) {
                ActionTile("Назад", Icons.Default.ArrowBack, canGoBack, Modifier.weight(1f), onBack)
                ActionTile("Вперёд", Icons.Default.ArrowForward, canGoForward, Modifier.weight(1f), onForward)
                ActionTile("Обновить", Icons.Default.Refresh, true, Modifier.weight(1f), onReload)
                ActionTile("Новая", Icons.Default.Add, true, Modifier.weight(1f), onNewTab)
                ActionTile("Вкладки", Icons.Default.Tab, true, Modifier.weight(1f), onTabs)
            }
            Spacer(Modifier.height(6.dp))
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceEvenly) {
                ActionTile("Домой", Icons.Default.Home, true, Modifier.weight(1f), onHome)
                ActionTile("Инкогнито", Icons.Default.VisibilityOff, true, Modifier.weight(1f), onIncognito)
                ActionTile("Настройки", Icons.Default.Settings, true, Modifier.weight(1f), onSettings)
            }
        }
    }
}

@Composable
private fun FullPanel(
    address: String, onAddressChange: (String) -> Unit, onSubmit: () -> Unit,
    tabs: List<BrowserTab>, activeId: String, canGoBack: Boolean, canGoForward: Boolean,
    onAction: (String) -> Unit, onSelectTab: (String) -> Unit,
    onCloseTab: (String) -> Unit, onPauseTab: (String) -> Unit
) {
    val rows = listOf(
        listOf("Назад", "Вперёд", "Обновить", "Стоп", "Новая"),
        listOf("Вкладки", "Инкогнито", "Адрес", "Домой", "Настройки"),
        listOf("Закладки", "История", "Загрузки", "Копировать", "Поделиться")
    )
    val icons = mapOf(
        "Назад" to Icons.Default.ArrowBack, "Вперёд" to Icons.Default.ArrowForward,
        "Обновить" to Icons.Default.Refresh, "Стоп" to Icons.Default.Close,
        "Новая" to Icons.Default.Add, "Вкладки" to Icons.Default.Tab,
        "Инкогнито" to Icons.Default.VisibilityOff, "Адрес" to Icons.Default.Edit,
        "Домой" to Icons.Default.Home, "Настройки" to Icons.Default.Settings,
        "Закладки" to Icons.Default.Bookmark, "История" to Icons.Default.History,
        "Загрузки" to Icons.Default.Download,
        "Копировать" to Icons.Default.ContentCopy, "Поделиться" to Icons.Default.Share,
        "Свернуть" to Icons.Default.Close
    )
    Surface(Modifier.fillMaxWidth().padding(8.dp).heightIn(max = 620.dp), shape = RoundedCornerShape(24.dp), tonalElevation = 8.dp, shadowElevation = 10.dp) {
        Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(10.dp), verticalArrangement = Arrangement.spacedBy(7.dp)) {
            AddressBar(address, onAddressChange, onSubmit, "Адрес или поиск")
            rows.forEach { row ->
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceEvenly) {
                    row.forEach { title ->
                        val enabled = when (title) {
                            "Назад" -> canGoBack
                            "Вперёд" -> canGoForward
                            "Закрыть" -> tabs.size > 1
                            else -> true
                        }
                        ActionTile(title, icons[title] ?: Icons.Default.Public, enabled, Modifier.weight(1f)) { onAction(title) }
                    }
                }
            }
            Text("Недавние вкладки", style = MaterialTheme.typography.titleSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            tabs.take(6).forEach { tab ->
                Row(
                    Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp))
                        .background(if (tab.id == activeId) MaterialTheme.colorScheme.secondaryContainer else MaterialTheme.colorScheme.surfaceVariant)
                        .clickable { onSelectTab(tab.id) }.padding(horizontal = 8.dp, vertical = 6.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    TabPreview(tab, Modifier.size(52.dp, 40.dp))
                    Spacer(Modifier.width(8.dp))
                    Column(Modifier.weight(1f)) {
                        Text(tab.title, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.labelLarge)
                        Text(if (tab.isHome) "Домашняя страница" else tab.url, maxLines = 1, overflow = TextOverflow.Ellipsis,
                            style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    if (tab.isMediaPlaying) {
                        IconButton(onClick = { onPauseTab(tab.id) }, modifier = Modifier.size(40.dp)) {
                            Icon(Icons.Default.Pause, contentDescription = "Пауза видео")
                        }
                    } else {
                        Spacer(Modifier.size(40.dp))
                    }
                    IconButton(onClick = { onCloseTab(tab.id) }, modifier = Modifier.size(40.dp)) {
                        Icon(Icons.Default.Close, contentDescription = "Закрыть вкладку")
                    }
                }
            }
        }
    }
}

@Composable
private fun TabPreview(tab: BrowserTab, modifier: Modifier = Modifier, privateTint: androidx.compose.ui.graphics.Color = MaterialTheme.colorScheme.onSurfaceVariant) {
    Box(modifier.clip(RoundedCornerShape(8.dp)).background(MaterialTheme.colorScheme.surfaceVariant), contentAlignment = Alignment.Center) {
        val bitmap = tab.previewBitmap
        if (bitmap != null) {
            Image(bitmap.asImageBitmap(), contentDescription = "Предпросмотр вкладки", modifier = Modifier.fillMaxSize(), contentScale = ContentScale.Crop)
        } else {
            Icon(if (tab.isIncognito) Icons.Default.VisibilityOff else Icons.Default.Public, contentDescription = null, tint = privateTint)
        }
    }
}

@Composable
private fun TabSwitcher(
    tabs: List<BrowserTab>, showPrivate: Boolean, onModeChange: (Boolean) -> Unit,
    onSelect: (String) -> Unit, onClose: (String) -> Unit, onPause: (String) -> Unit, onNew: () -> Unit,
    onCloseAll: () -> Unit, onDismiss: () -> Unit
) {
    val bg = if (showPrivate) androidx.compose.ui.graphics.Color(0xFF202027) else MaterialTheme.colorScheme.background
    val fg = if (showPrivate) androidx.compose.ui.graphics.Color(0xFFF1EFF8) else MaterialTheme.colorScheme.onBackground
    Surface(Modifier.fillMaxSize(), color = bg) {
        Column(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding().padding(horizontal = 14.dp)) {
            Row(Modifier.fillMaxWidth().padding(vertical = 12.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.SpaceBetween) {
                TextButton(onClick = onDismiss) {
                    Icon(Icons.Default.ArrowBack, contentDescription = "Назад")
                    Text("Назад")
                }
                Text("Вкладки", style = MaterialTheme.typography.headlineSmall, color = fg, modifier = Modifier.weight(1f))
                TextButton(onClick = onNew) { Icon(Icons.Default.Add, null); Text("Новая") }
            }
            Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(24.dp)).background(MaterialTheme.colorScheme.surfaceVariant).padding(4.dp)) {
                listOf(false to "Обычные", true to "Инкогнито").forEach { (privateMode, label) ->
                    Box(
                        Modifier.weight(1f).clip(RoundedCornerShape(20.dp))
                            .background(if (showPrivate == privateMode) MaterialTheme.colorScheme.primaryContainer else androidx.compose.ui.graphics.Color.Transparent)
                            .clickable { onModeChange(privateMode) }.padding(vertical = 10.dp),
                        contentAlignment = Alignment.Center
                    ) { Text(label, color = if (showPrivate == privateMode) MaterialTheme.colorScheme.onPrimaryContainer else fg) }
                }
            }
            Spacer(Modifier.height(12.dp))
            Text(tabs.size.toString() + " открыто", color = fg.copy(alpha = 0.7f), style = MaterialTheme.typography.labelMedium)
            Spacer(Modifier.height(8.dp))
            if (tabs.isEmpty()) Text(if (showPrivate) "Нет приватных вкладок" else "Нет открытых вкладок", color = fg.copy(alpha = 0.7f))
            LazyColumn(verticalArrangement = Arrangement.spacedBy(9.dp), modifier = Modifier.weight(1f)) {
                items(tabs, key = { it.id }) { tab ->
                    Surface(shape = RoundedCornerShape(16.dp), color = if (showPrivate) androidx.compose.ui.graphics.Color(0xFF30303A) else MaterialTheme.colorScheme.surface, tonalElevation = 2.dp) {
                        Row(Modifier.fillMaxWidth().clickable { onSelect(tab.id) }.padding(horizontal = 8.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                            TabPreview(tab, Modifier.size(76.dp, 58.dp), privateTint = fg)
                            Spacer(Modifier.width(10.dp))
                            Column(Modifier.weight(1f)) {
                                Text(tab.title, color = fg, style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                Text(if (tab.isHome) "Домашняя страница" else tab.url, color = fg.copy(alpha = 0.7f), style = MaterialTheme.typography.bodySmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            }
                            if (tab.isMediaPlaying) {
                                IconButton(onClick = { onPause(tab.id) }, modifier = Modifier.size(40.dp)) {
                                    Icon(Icons.Default.Pause, contentDescription = "Пауза видео", tint = fg)
                                }
                            } else {
                                Spacer(Modifier.size(40.dp))
                            }
                            IconButton(onClick = { onClose(tab.id) }, modifier = Modifier.size(40.dp)) {
                                Icon(Icons.Default.Close, contentDescription = "Закрыть вкладку", tint = fg)
                            }
                        }
                    }
                }
            }
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
                TextButton(onClick = onCloseAll) { Text("Закрыть все вкладки") }
            }
            if (showPrivate) Text("Приватные вкладки не сохраняются после завершения сессии.", color = fg.copy(alpha = 0.65f),
                style = MaterialTheme.typography.bodySmall, modifier = Modifier.padding(bottom = 10.dp))
        }
    }
}

@Composable
private fun SettingsScreen(
    category: String, onCategoryChange: (String) -> Unit, settings: BrowserSettingsStore, appVersion: String,
    onClose: () -> Unit, onResetInterface: () -> Unit,
    onChooseDownloadDirectory: () -> Unit,
    onDownloadAskLocationChange: (Boolean) -> Unit,
    onClearDownloadDirectory: () -> Unit,
    onCopyPipDiagnostics: () -> Unit,
    onClearPipDiagnostics: () -> Unit,
    settingsRevision: Int
) {
    val categories = remember(settingsRevision) { listOf(
        "Вкладки" to "Открытие ссылок и поведение вкладок",
        "Поиск" to "Поисковая система по умолчанию",
        "Плавающая кнопка" to "Размер, прозрачность и положение кнопки",
        "Загрузки" to "Уведомления и место сохранения файлов",
        "Диагностика PiP" to "Сбор технического журнала для поиска причины"
    ) }
    Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
        Column(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding()) {
            Row(Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                TextButton(onClick = { if (category == "Главная") onClose() else onCategoryChange("Главная") }) {
                    Icon(Icons.Default.ArrowBack, null)
                    Text(if (category == "Главная") "Закрыть" else "Назад")
                }
                Text(if (category == "Главная") "Настройки" else category, style = MaterialTheme.typography.titleLarge, modifier = Modifier.padding(start = 10.dp))
            }
            if (category == "Главная") {
                LazyColumn(contentPadding = PaddingValues(horizontal = 14.dp, vertical = 8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    items(categories) { item ->
                        Surface(Modifier.fillMaxWidth().clickable { onCategoryChange(item.first) }, shape = RoundedCornerShape(16.dp), color = MaterialTheme.colorScheme.surfaceVariant) {
                            Column(Modifier.padding(16.dp)) {
                                Text(item.first, style = MaterialTheme.typography.titleMedium)
                                Text(item.second, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            }
                        }
                    }
                    item {
                        Spacer(Modifier.height(18.dp))
                        Surface(
                            modifier = Modifier.fillMaxWidth().padding(top = 8.dp, bottom = 10.dp),
                            shape = RoundedCornerShape(14.dp),
                            color = MaterialTheme.colorScheme.surfaceVariant
                        ) {
                            Row(
                                modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 12.dp),
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                                    Text("Humshri", style = MaterialTheme.typography.titleSmall)
                                    Text("Версия браузера", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                }
                                Text(appVersion, style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.primary)
                            }
                        }
                    }
                }
            } else {
                Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    when (category) {
                        "Поиск" -> {
                            SettingsGroup("ПОИСКОВАЯ СИСТЕМА ПО УМОЛЧАНИЮ") {
                                BrowserSettingsStore.SearchEngine.values().forEachIndexed { index, engine ->
                                    if (index > 0) HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                                    Row(Modifier.fillMaxWidth().clickable { settings.searchEngine = engine }.padding(14.dp), verticalAlignment = Alignment.CenterVertically) {
                                        Column(Modifier.weight(1f)) {
                                            Text(engine.label, style = MaterialTheme.typography.titleSmall)
                                            Text(engine.description, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                        }
                                        RadioButton(selected = settings.searchEngine == engine, onClick = { settings.searchEngine = engine })
                                    }
                                }
                            }
                            SettingsResetButton("Вернуть Google") { settings.resetSearch() }
                        }
                        "Вкладки" -> {
                            SettingsGroup("ОТКРЫТИЕ ССЫЛОК") {
                                SettingsToggle("Открывать ссылки в новой вкладке", "Использовать отдельную вкладку для ссылок", settings.openLinksInNewTab) { settings.openLinksInNewTab = it }
                                HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                                SettingsToggle("Открывать новые вкладки в фоне", "Оставаться на текущей странице", settings.openNewTabsInBackground) { settings.openNewTabsInBackground = it }
                            }
                            SettingsResetButton("Сбросить настройки вкладок") { settings.resetTabs() }
                        }
                        "Загрузки" -> {
                            SettingsGroup("МЕСТО СОХРАНЕНИЯ ФАЙЛОВ") {
                                SettingsToggle(
                                    "Спрашивать место для каждого файла",
                                    "Показывать системный выбор имени и папки при каждой загрузке",
                                    settings.askDownloadLocation
                                ) { onDownloadAskLocationChange(it) }
                                HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                                Column(
                                    Modifier.fillMaxWidth().padding(16.dp),
                                    verticalArrangement = Arrangement.spacedBy(8.dp)
                                ) {
                                    Text("Папка по умолчанию", style = MaterialTheme.typography.titleSmall)
                                    Text(
                                        if (settings.downloadDirectoryUri.isNullOrBlank()) {
                                            "Папка загрузок Humshri (папка приложения)"
                                        } else {
                                            "Выбрана папка, указанная в системном хранилище"
                                        },
                                        style = MaterialTheme.typography.bodySmall,
                                        color = MaterialTheme.colorScheme.onSurfaceVariant
                                    )
                                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                        TextButton(onClick = onChooseDownloadDirectory) { Text("Выбрать папку") }
                                        if (!settings.downloadDirectoryUri.isNullOrBlank()) {
                                            TextButton(onClick = onClearDownloadDirectory) {
                                                Text("Сбросить")
                                            }
                                        }
                                    }
                                }
                            }
                        }
                        "Плавающая кнопка" -> {
                            SettingsGroup("ПЛАВАЮЩАЯ КНОПКА") {
                                Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                    Text("Размер: " + settings.floatingButtonSize + " dp")
                                    Slider(value = settings.floatingButtonSize.toFloat(), onValueChange = { settings.floatingButtonSize = it.toInt() }, valueRange = 32f..64f)
                                    Text("Непрозрачность: " + (settings.floatingButtonOpacity * 100).toInt() + "%")
                                    Slider(value = settings.floatingButtonOpacity, onValueChange = { settings.floatingButtonOpacity = it }, valueRange = 0.25f..1f)
                                    Text("Кнопка автоматически становится полупрозрачной после 3 секунд бездействия.", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                }
                            }
                            SettingsResetButton("Сбросить настройки кнопки") { onResetInterface() }
                        }
                        "Диагностика PiP" -> {
                            SettingsGroup("ТЕХНИЧЕСКИЙ ЖУРНАЛ") {
                                Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                                    Text(
                                        "Журнал содержит этапы запроса PiP, ответы GeckoView и Android, состояние Activity и системное разрешение PiP. Адреса страниц, содержимое видео и токены не записываются.",
                                        style = MaterialTheme.typography.bodySmall,
                                        color = MaterialTheme.colorScheme.onSurfaceVariant
                                    )
                                    Button(onClick = onCopyPipDiagnostics, modifier = Modifier.fillMaxWidth()) {
                                        Text("Скопировать журнал PiP")
                                    }
                                    TextButton(onClick = onClearPipDiagnostics, modifier = Modifier.align(Alignment.End)) {
                                        Text("Очистить журнал")
                                    }
                                }
                            }
                        }
                        else -> {
                            SettingsGroup(category.uppercase()) {
                                Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                    Text("Этот раздел входит в концепцию Humshri и переносится на GeckoView отдельным этапом.", style = MaterialTheme.typography.bodyMedium)
                                    Text("Настройки появятся здесь после подключения реальной функции. Неактивные переключатели не показываются.", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun SettingsGroup(title: String, content: @Composable ColumnScope.() -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(title, style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Surface(Modifier.fillMaxWidth(), shape = RoundedCornerShape(20.dp), color = MaterialTheme.colorScheme.surfaceVariant) {
            Column(content = content)
        }
    }
}

@Composable
private fun SettingsToggle(title: String, description: String, checked: Boolean, onChange: (Boolean) -> Unit) {
    Row(Modifier.fillMaxWidth().clickable { onChange(!checked) }.padding(horizontal = 16.dp, vertical = 12.dp), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
            Text(title, style = MaterialTheme.typography.titleSmall)
            Text(description, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        Switch(checked = checked, onCheckedChange = onChange)
    }
}

@Composable
private fun SettingsResetButton(label: String, onClick: () -> Unit) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End) {
        TextButton(onClick = onClick) { Text(label) }
    }
}

private enum class LibraryScreen { BOOKMARKS, HISTORY }

@Composable
private fun BrowserLibraryScreen(
    screen: LibraryScreen,
    bookmarks: List<BookmarkEntry>,
    history: List<HistoryEntry>,
    currentUrl: String,
    currentIsIncognito: Boolean,
    currentIsBookmarked: Boolean,
    onToggleCurrentBookmark: () -> Unit,
    onOpen: (String) -> Unit,
    onRemoveBookmark: (String) -> Unit,
    onDeleteHistory: (String) -> Unit,
    onClearHistory: () -> Unit,
    onDismiss: () -> Unit
) {
    var confirmClear by remember { mutableStateOf(false) }
    val title = if (screen == LibraryScreen.BOOKMARKS) "Закладки" else "История"
    Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
        Column(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding()) {
            Row(
                Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                IconButton(onClick = onDismiss) { Icon(Icons.Default.ArrowBack, contentDescription = "Назад") }
                Text(title, style = MaterialTheme.typography.titleLarge, modifier = Modifier.weight(1f))
                if (screen == LibraryScreen.BOOKMARKS) {
                    TextButton(
                        enabled = !currentIsIncognito && currentUrl.startsWithWebUrl(),
                        onClick = onToggleCurrentBookmark
                    ) {
                        Icon(Icons.Default.Bookmark, contentDescription = null)
                        Text(if (currentIsBookmarked) "Убрать" else "Добавить")
                    }
                } else if (!currentIsIncognito && history.isNotEmpty()) {
                    TextButton(onClick = { confirmClear = true }) { Text("Очистить") }
                }
            }

            if (screen == LibraryScreen.BOOKMARKS) {
                if (currentIsIncognito) {
                    Text(
                        "В приватном режиме можно открывать сохранённые закладки, но нельзя добавлять или изменять их.",
                        modifier = Modifier.padding(horizontal = 18.dp, vertical = 6.dp),
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
                if (bookmarks.isEmpty()) {
                    LibraryEmptyState("Здесь пока нет закладок", "Открой обычную вкладку и добавь текущую страницу.")
                } else {
                    LazyColumn(
                        modifier = Modifier.fillMaxSize(),
                        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        items(bookmarks, key = { it.id }) { item ->
                            Surface(
                                shape = RoundedCornerShape(14.dp),
                                color = MaterialTheme.colorScheme.surfaceVariant
                            ) {
                                Row(
                                    Modifier.fillMaxWidth().padding(start = 14.dp, end = 4.dp, top = 8.dp, bottom = 8.dp),
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    Column(Modifier.weight(1f).clickable { onOpen(item.url) }.padding(vertical = 5.dp)) {
                                        Text(item.title, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.titleSmall)
                                        Text(item.url, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                    }
                                    if (!currentIsIncognito) IconButton(onClick = { onRemoveBookmark(item.id) }) {
                                        Icon(Icons.Default.Delete, contentDescription = "Удалить закладку")
                                    }
                                }
                            }
                        }
                    }
                }
            } else {
                if (currentIsIncognito) {
                    LibraryEmptyState("История скрыта", "В приватном режиме история не записывается и не показывается.")
                } else if (history.isEmpty()) {
                    LibraryEmptyState("История пуста", "Посещённые сайты появятся здесь.")
                } else {
                    LazyColumn(
                        modifier = Modifier.fillMaxSize(),
                        contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        items(history, key = { it.id }) { item ->
                            Surface(
                                shape = RoundedCornerShape(14.dp),
                                color = MaterialTheme.colorScheme.surfaceVariant
                            ) {
                                Row(
                                    Modifier.fillMaxWidth().padding(start = 14.dp, end = 4.dp, top = 8.dp, bottom = 8.dp),
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    Column(Modifier.weight(1f).clickable { onOpen(item.url) }.padding(vertical = 5.dp)) {
                                        Text(item.title, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.titleSmall)
                                        Text(item.url, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                                        Text(
                                            DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT).format(Date(item.visitedAt)),
                                            style = MaterialTheme.typography.labelSmall,
                                            color = MaterialTheme.colorScheme.onSurfaceVariant
                                        )
                                    }
                                    IconButton(onClick = { onDeleteHistory(item.id) }) {
                                        Icon(Icons.Default.Delete, contentDescription = "Удалить запись")
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    if (confirmClear) {
        AlertDialog(
            onDismissRequest = { confirmClear = false },
            title = { Text("Очистить историю?") },
            text = { Text("Все записи истории будут удалены.") },
            confirmButton = {
                TextButton(onClick = { onClearHistory(); confirmClear = false }) { Text("Очистить") }
            },
            dismissButton = {
                TextButton(onClick = { confirmClear = false }) { Text("Отмена") }
            }
        )
    }
}

@Composable
private fun BrowserDownloadsScreen(
    downloads: List<BrowserDownload>,
    onOpen: (BrowserDownload) -> Unit,
    onShare: (BrowserDownload) -> Unit,
    onRemove: (BrowserDownload) -> Unit,
    onDismiss: () -> Unit
) {
    Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
        Column(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding()) {
            Row(
                Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                IconButton(onClick = onDismiss) {
                    Icon(Icons.Default.ArrowBack, contentDescription = "Назад")
                }
                Text("Загрузки", style = MaterialTheme.typography.titleLarge, modifier = Modifier.weight(1f))
                Text(
                    downloads.size.toString(),
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(end = 12.dp)
                )
            }

            if (downloads.isEmpty()) {
                LibraryEmptyState("Загрузок пока нет", "Файлы, загруженные через браузер, появятся здесь.")
            } else {
                LazyColumn(
                    modifier = Modifier.fillMaxSize(),
                    contentPadding = PaddingValues(horizontal = 12.dp, vertical = 8.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    items(downloads, key = { it.id }) { item ->
                        val fileExists = item.status == BrowserDownloadStatus.COMPLETED &&
                            LocalContext.current.let { BrowserDownloadFiles.exists(it, item) }
                        Surface(
                            shape = RoundedCornerShape(14.dp),
                            color = MaterialTheme.colorScheme.surfaceVariant
                        ) {
                            Column(Modifier.fillMaxWidth().padding(12.dp)) {
                                Text(
                                    item.fileName,
                                    style = MaterialTheme.typography.titleSmall,
                                    maxLines = 2,
                                    overflow = TextOverflow.Ellipsis
                                )
                                Spacer(Modifier.height(3.dp))
                                val statusText = when (item.status) {
                                    BrowserDownloadStatus.QUEUED -> "В очереди"
                                    BrowserDownloadStatus.DOWNLOADING -> "Загрузка"
                                    BrowserDownloadStatus.COMPLETED -> if (fileExists) "Завершено" else "Файл не найден"
                                    BrowserDownloadStatus.FAILED -> "Ошибка"
                                }
                                Text(
                                    statusText + if (item.totalBytes > 0L) {
                                        " · ${formatDownloadSize(item.downloadedBytes)} / ${formatDownloadSize(item.totalBytes)}"
                                    } else {
                                        " · ${formatDownloadSize(item.downloadedBytes)}"
                                    },
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant
                                )
                                if (item.status == BrowserDownloadStatus.QUEUED ||
                                    item.status == BrowserDownloadStatus.DOWNLOADING
                                ) {
                                    Spacer(Modifier.height(8.dp))
                                    val progress = if (item.totalBytes > 0L) {
                                        (item.downloadedBytes.toFloat() / item.totalBytes).coerceIn(0f, 1f)
                                    } else 0f
                                    if (item.totalBytes > 0L) {
                                        LinearProgressIndicator(progress = progress, modifier = Modifier.fillMaxWidth())
                                    } else {
                                        LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
                                    }
                                }
                                if (!item.errorMessage.isNullOrBlank()) {
                                    Text(
                                        item.errorMessage,
                                        style = MaterialTheme.typography.bodySmall,
                                        color = MaterialTheme.colorScheme.error
                                    )
                                }
                                Row(
                                    Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.End,
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    if (fileExists) {
                                        TextButton(onClick = { onShare(item) }) { Text("Поделиться") }
                                        TextButton(onClick = { onOpen(item) }) { Text("Открыть") }
                                    }
                                    TextButton(
                                        enabled = item.status != BrowserDownloadStatus.QUEUED &&
                                            item.status != BrowserDownloadStatus.DOWNLOADING,
                                        onClick = { onRemove(item) }
                                    ) {
                                        Icon(Icons.Default.Delete, contentDescription = null)
                                        Text("Удалить")
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

private fun formatDownloadSize(bytes: Long): String {
    if (bytes < 1024L) return "${bytes.coerceAtLeast(0L)} Б"
    val units = listOf("КБ", "МБ", "ГБ")
    var value = bytes.toDouble()
    var unit = 0
    while (value >= 1024.0 && unit < units.lastIndex) {
        value /= 1024.0
        unit++
    }
    return String.format(java.util.Locale.getDefault(), "%.1f %s", value, units[unit])
}

@Composable
private fun LibraryEmptyState(title: String, description: String) {
    Column(
        Modifier.fillMaxSize().padding(28.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center
    ) {
        Icon(Icons.Default.Bookmark, contentDescription = null, modifier = Modifier.size(36.dp), tint = MaterialTheme.colorScheme.onSurfaceVariant)
        Spacer(Modifier.height(12.dp))
        Text(title, style = MaterialTheme.typography.titleMedium)
        Text(description, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

private fun String.startsWithWebUrl(): Boolean =
    startsWith("https://", ignoreCase = true) || startsWith("http://", ignoreCase = true)

@Composable
private fun AddressBar(value: String, onValueChange: (String) -> Unit, onSubmit: () -> Unit, placeholder: String) {
    val keyboardController = androidx.compose.ui.platform.LocalSoftwareKeyboardController.current
    val submit: () -> Unit = {
        onSubmit()
        keyboardController?.hide()
    }
    Surface(Modifier.fillMaxWidth().height(48.dp), shape = RoundedCornerShape(24.dp), color = MaterialTheme.colorScheme.surfaceVariant) {
        Row(Modifier.fillMaxSize().padding(start = 14.dp, end = 4.dp), verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.weight(1f), contentAlignment = Alignment.CenterStart) {
                if (value.isEmpty()) Text(placeholder, color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodyMedium)
                BasicTextField(
                    value = value,
                    onValueChange = onValueChange,
                    singleLine = true,
                    keyboardOptions = KeyboardOptions(imeAction = ImeAction.Go),
                    keyboardActions = KeyboardActions(
                        onGo = { submit() },
                        onSearch = { submit() },
                        onDone = { submit() }
                    ),
                    textStyle = MaterialTheme.typography.bodyMedium.copy(color = MaterialTheme.colorScheme.onSurface),
                    cursorBrush = SolidColor(MaterialTheme.colorScheme.primary),
                    modifier = Modifier.fillMaxWidth()
                )
            }
            IconButton(onClick = submit, modifier = Modifier.size(40.dp)) {
                Icon(Icons.Default.ArrowForward, contentDescription = "Перейти")
            }
        }
    }
}

@Composable
private fun ActionTile(title: String, icon: ImageVector, enabled: Boolean, modifier: Modifier = Modifier, onClick: () -> Unit) {
    Column(
        modifier = modifier.clip(RoundedCornerShape(10.dp)).clickable(enabled = enabled, onClick = onClick).padding(vertical = 6.dp, horizontal = 2.dp),
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Icon(icon, contentDescription = title, tint = if (enabled) MaterialTheme.colorScheme.onSurface else MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.4f))
        Text(title, style = MaterialTheme.typography.labelSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

private fun copyText(context: android.content.Context, value: String) {
    context.getSystemService(ClipboardManager::class.java)?.setPrimaryClip(ClipData.newPlainText("URL", value))
}

private fun shareText(context: android.content.Context, value: String) {
    val send = Intent(Intent.ACTION_SEND).apply {
        type = "text/plain"
        putExtra(Intent.EXTRA_TEXT, value)
    }
    context.startActivity(Intent.createChooser(send, "Поделиться ссылкой"))
}
