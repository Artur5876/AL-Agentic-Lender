package ie.mtu.agenticlender.navigation

// The app's screens: route names, the title shown in the top bar,
// and which screens are tabs in the bottom bar.
// Plain Kotlin only (no Android), so it can be unit tested on its own.

// Route names used by the NavHost in AppNavigation.kt
object Routes {
    const val LOGIN = "login"
    const val REGISTER = "register"
    const val PROPERTY_CHECKER = "propertyChecker"
    const val BORROWING_ESTIMATE = "borrowingEstimate"
    const val LOAN_APPLICATION = "loanApplication"
    const val MY_APPLICATION = "myApplication"
    const val SUPPORT_REQUEST = "supportRequest"
    const val REVIEW = "review"
    // AL-10 US-141: {applicationId} is filled in with the real ID, e.g. "messages/AL-2026-0117"
    const val MESSAGES = "messages/{applicationId}"
}

// Builds the route to open one application's messages, e.g. "messages/AL-2026-0117"
fun messagesRoute(applicationId: String): String = "messages/$applicationId"


// One tab in the bottom bar: which screen it opens and its short name
data class BottomTab(val route: String, val label: String)

// The bottom bar tabs, left to right
val BOTTOM_TABS = listOf(
    BottomTab(Routes.PROPERTY_CHECKER, "Home"),
    BottomTab(Routes.MY_APPLICATION, "My application"),
    BottomTab(Routes.BORROWING_ESTIMATE, "Estimate"),
    BottomTab(Routes.SUPPORT_REQUEST, "Help")
)

// The title shown in the top bar for each screen
fun screenTitle(route: String?): String {
    return when (route) {
        Routes.PROPERTY_CHECKER -> "Property Checker"
        Routes.BORROWING_ESTIMATE -> "How much could I borrow?"
        Routes.LOAN_APPLICATION -> "Loan Application"
        Routes.MY_APPLICATION -> "My Application"
        Routes.SUPPORT_REQUEST -> "Get help"
        Routes.REVIEW -> "Rate our service"
        Routes.MESSAGES -> "Messages"
        else -> "Agentic Lender"
    }
}

// The top and bottom bars are hidden on Login and Register (you're not logged in yet)
fun showsBars(route: String?): Boolean {
    return route != null && route != Routes.LOGIN && route != Routes.REGISTER
}

// Tab screens don't need a back arrow (you switch with the bottom bar).
// Other screens (Loan Application, Rate our service, Messages) get one.
fun showsBackArrow(route: String?): Boolean {
    return BOTTOM_TABS.none { it.route == route }
}