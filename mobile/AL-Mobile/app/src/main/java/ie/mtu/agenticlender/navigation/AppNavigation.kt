package ie.mtu.agenticlender.navigation

import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.ExitToApp
import androidx.compose.material.icons.automirrored.filled.List
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.navigation.NavHostController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import androidx.navigation.NavType
import androidx.navigation.navArgument
import com.google.firebase.auth.FirebaseAuth
import ie.mtu.agenticlender.api.ValuationDraft
import ie.mtu.agenticlender.screens.BorrowingEstimateScreen
import ie.mtu.agenticlender.screens.LoanApplicationScreen
import ie.mtu.agenticlender.screens.LoginScreen
import ie.mtu.agenticlender.screens.MessagesScreen
import ie.mtu.agenticlender.screens.MyApplicationScreen
import ie.mtu.agenticlender.screens.PropertyCheckerScreen
import ie.mtu.agenticlender.screens.RegisterScreen
import ie.mtu.agenticlender.screens.ReviewScreen
import ie.mtu.agenticlender.screens.SupportRequestScreen

@Composable
fun AppNavigation() {

    val navController = rememberNavController()
    var valuationDraft by remember { mutableStateOf<ValuationDraft?>(null) }

    // Which screen is showing now. Updates every time the screen changes,
    // so the top bar title and the selected bottom tab follow along.
    val currentEntry by navController.currentBackStackEntryAsState()
    val currentRoute = currentEntry?.destination?.route

    // AL-2 US-102: if the borrower is still signed in from last time, skip Login and open Home.
    // Firebase remembers the sign-in after the app is closed, until they log out.
    // remember{} works this out once, when the app opens.
    val startRoute = remember {
        if (FirebaseAuth.getInstance().currentUser != null) Routes.PROPERTY_CHECKER else Routes.LOGIN
    }

    // Scaffold puts the top bar, the screen and the bottom bar in the right places
    Scaffold(
        topBar = {
            if (showsBars(currentRoute)) {
                AppTopBar(
                    title = screenTitle(currentRoute),
                    showBack = showsBackArrow(currentRoute),
                    onBack = { navController.popBackStack() },
                    onLogout = { logOut(navController) }
                )
            }
        },
        bottomBar = {
            if (showsBars(currentRoute)) {
                AppBottomBar(currentRoute, navController)
            }
        }
    ) { innerPadding ->

        NavHost(
            navController = navController,
            startDestination = startRoute,
            // Keeps each screen between the top bar and the bottom bar
            modifier = Modifier.padding(innerPadding)
        ) {

            composable(Routes.LOGIN) {

                LoginScreen(
                    onLoginSuccess = {
                        navController.navigate(Routes.PROPERTY_CHECKER) {
                            popUpTo(Routes.LOGIN) { inclusive = true }
                        }
                    },
                    onRegisterClick = {
                        navController.navigate(Routes.REGISTER)
                    }
                )
            }

            composable(Routes.REGISTER) {

                RegisterScreen(
                    onRegisterSuccess = {
                        navController.navigate(Routes.PROPERTY_CHECKER) {
                            popUpTo(Routes.REGISTER) { inclusive = true }
                        }
                    },
                    onBackToLogin = {
                        navController.popBackStack()
                    }
                )
            }

            // Home tab
            composable(Routes.PROPERTY_CHECKER) {

                PropertyCheckerScreen(
                    onContinue = { draft ->
                        valuationDraft = draft
                        navController.navigate(Routes.LOAN_APPLICATION)
                    }
                )
            }

            // Estimate tab: AL-3 US-111 Enter income, debts, deposit and term for borrowing estimate
            composable(Routes.BORROWING_ESTIMATE) {

                BorrowingEstimateScreen()
            }

            composable(Routes.LOAN_APPLICATION) {

                LoanApplicationScreen(
                    valuationDraft = valuationDraft,
                    // AL-8 / AL-7: after submitting, follow the application's progress
                    onViewApplication = {
                        openTab(navController, Routes.MY_APPLICATION)
                    }
                )
            }

            // My application tab: AL-8 US-132 timeline, AL-7 US-131 LTV and DTI, AL-9 US-133 loan note
            composable(Routes.MY_APPLICATION) {

                MyApplicationScreen(
                    // AL-10 US-141: open the chat for this application
                    onMessageBroker = { applicationId ->
                        navController.navigate(messagesRoute(applicationId))
                    }
                )
            }

            // AL-10 US-141 Message my assigned broker or lending officer.
            // The application ID comes from the route, e.g. "messages/AL-2026-0117".
            composable(
                route = Routes.MESSAGES,
                arguments = listOf(navArgument("applicationId") { type = NavType.StringType })
            ) { entry ->

                val applicationId = entry.arguments?.getString("applicationId") ?: ""
                MessagesScreen(applicationId = applicationId)
            }

            // Help tab: AL-12 US-161 Submit a support request
            composable(Routes.SUPPORT_REQUEST) {

                SupportRequestScreen(
                    onRateService = {
                        navController.navigate(Routes.REVIEW)
                    }
                )
            }

            // AL-13 US-162 Rate and review the service
            composable(Routes.REVIEW) {

                ReviewScreen()
            }
        }
    }
}

// The coloured bar at the top: the screen's title, a back arrow on screens that need one,
// and a Logout button on the right
@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun AppTopBar(title: String, showBack: Boolean, onBack: () -> Unit, onLogout: () -> Unit) {
    TopAppBar(
        title = { Text(title) },
        navigationIcon = {
            if (showBack) {
                IconButton(onClick = onBack) {
                    Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Back")
                }
            }
        },
        // AL-2 US-102: Logout button on the right of the bar
        actions = {
            IconButton(onClick = onLogout) {
                Icon(Icons.AutoMirrored.Filled.ExitToApp, contentDescription = "Log out")
            }
        },
        // The app's main colour as the background, with white text and icons
        colors = TopAppBarDefaults.topAppBarColors(
            containerColor = MaterialTheme.colorScheme.primary,
            titleContentColor = MaterialTheme.colorScheme.onPrimary,
            navigationIconContentColor = MaterialTheme.colorScheme.onPrimary,
            actionIconContentColor = MaterialTheme.colorScheme.onPrimary
        )
    )
}

// The bar at the bottom with the four tabs
@Composable
private fun AppBottomBar(currentRoute: String?, navController: NavHostController) {
    NavigationBar {
        BOTTOM_TABS.forEach { tab ->
            NavigationBarItem(
                selected = currentRoute == tab.route,
                onClick = { openTab(navController, tab.route) },
                icon = { Icon(tabIcon(tab.route), contentDescription = tab.label) },
                label = { Text(tab.label) }
            )
        }
    }
}

// The icon for each tab
private fun tabIcon(route: String): ImageVector {
    return when (route) {
        Routes.PROPERTY_CHECKER -> Icons.Filled.Home
        Routes.MY_APPLICATION -> Icons.AutoMirrored.Filled.List
        Routes.BORROWING_ESTIMATE -> Icons.Filled.Search
        else -> Icons.Filled.Info // Help
    }
}

// Opens a tab the standard Android way:
// - goes back to Home first, so pressing Back from any tab returns to Home (not through every tab)
// - doesn't open the same tab twice if you tap it again
// - remembers what you typed on a tab when you switch away and come back
private fun openTab(navController: NavHostController, route: String) {
    navController.navigate(route) {
        popUpTo(Routes.PROPERTY_CHECKER) { saveState = true }
        launchSingleTop = true
        restoreState = true
    }
}

// AL-2 US-102: signs the borrower out and goes back to Login.
// Clears every screen behind it, so pressing Back can't return into the app.
private fun logOut(navController: NavHostController) {
    FirebaseAuth.getInstance().signOut()
    navController.navigate(Routes.LOGIN) {
        popUpTo(navController.graph.id) { inclusive = true }
    }
}