"""WebView2's interfaces, as the host uses them: vtable indices and interface ids.

Numbers come from Microsoft's WebView2.h (SDK 1.0.x). Each is checked against the
real header on Windows CI (``scripts/uplink/check_webview2_header.py``): the header
is downloaded there with the loader DLL (``scripts/uplink/fetch_webview2.py``).
Indices count IUnknown's three methods first.
"""

from __future__ import annotations

from src.uplink.webhost.com import guid

# ICoreWebView2Environment
ENV_CREATE_CONTROLLER = 3  # CreateCoreWebView2Controller(HWND, handler)
ENV_CREATE_RESPONSE = 4  # CreateWebResourceResponse(stream, status, reason, headers, out)

# ICoreWebView2Controller
CTRL_PUT_IS_VISIBLE = 4
CTRL_PUT_BOUNDS = 6
CTRL_NOTIFY_PARENT_MOVED = 23  # NotifyParentWindowPositionChanged
CTRL_CLOSE = 24
CTRL_GET_CORE = 25  # get_CoreWebView2

# ICoreWebView2
WV_GET_SETTINGS = 3
WV_NAVIGATE = 5
WV_POST_JSON = 32  # PostWebMessageAsJson
WV_ADD_MESSAGE = 34  # add_WebMessageReceived
WV_REMOVE_MESSAGE = 35
WV_ADD_RESOURCE_REQUESTED = 55  # add_WebResourceRequested
WV_ADD_RESOURCE_FILTER = 57  # AddWebResourceRequestedFilter(uri, context)

# ICoreWebView2_3
WV3_TRY_SUSPEND = 68
WV3_RESUME = 69
WV3_SET_FOLDER_MAPPING = 71  # SetVirtualHostNameToFolderMapping

# ICoreWebView2Settings: put_ methods
SET_PUT_STATUS_BAR = 10
SET_PUT_DEV_TOOLS = 12
SET_PUT_CONTEXT_MENUS = 14
SET_PUT_HOST_OBJECTS = 16
SET_PUT_ZOOM_CONTROL = 18

# ICoreWebView2WebMessageReceivedEventArgs
MSG_GET_JSON = 4  # get_WebMessageAsJson

# ICoreWebView2WebResourceRequestedEventArgs and ICoreWebView2WebResourceRequest
RES_ARGS_GET_REQUEST = 3
RES_ARGS_PUT_RESPONSE = 5
REQ_GET_URI = 3

# COREWEBVIEW2_WEB_RESOURCE_CONTEXT
CONTEXT_DOCUMENT = 1

# COREWEBVIEW2_HOST_RESOURCE_ACCESS_KIND
ACCESS_ALLOW = 1
ACCESS_DENY_CORS = 2

IID_ICoreWebView2_3 = guid("{A0D6DF20-3B92-416D-AA0C-437A9C727857}")
IID_ENV_COMPLETED = guid("{4E8A3389-C9D8-4BD2-B6B5-124FEE6CC14D}")
IID_CONTROLLER_COMPLETED = guid("{6C4819F3-C9B7-4260-8127-C9F5BDE7F68C}")
IID_MESSAGE_RECEIVED = guid("{57213F19-00E6-49FA-8E07-898EA01ECBD2}")
IID_RESOURCE_REQUESTED = guid("{AB00B74C-15F1-4646-80E8-E76341D25D71}")
IID_TRY_SUSPEND_COMPLETED = guid("{00F206A7-9D17-4605-91F6-4E8E4DE192E3}")

# name in WebView2.h -> what we use, for the header check
CHECKED_METHODS = {
    "ICoreWebView2Environment": {
        "CreateCoreWebView2Controller": ENV_CREATE_CONTROLLER,
        "CreateWebResourceResponse": ENV_CREATE_RESPONSE,
    },
    "ICoreWebView2Controller": {
        "put_IsVisible": CTRL_PUT_IS_VISIBLE,
        "put_Bounds": CTRL_PUT_BOUNDS,
        "NotifyParentWindowPositionChanged": CTRL_NOTIFY_PARENT_MOVED,
        "Close": CTRL_CLOSE,
        "get_CoreWebView2": CTRL_GET_CORE,
    },
    "ICoreWebView2": {
        "get_Settings": WV_GET_SETTINGS,
        "Navigate": WV_NAVIGATE,
        "PostWebMessageAsJson": WV_POST_JSON,
        "add_WebMessageReceived": WV_ADD_MESSAGE,
        "remove_WebMessageReceived": WV_REMOVE_MESSAGE,
        "add_WebResourceRequested": WV_ADD_RESOURCE_REQUESTED,
        "AddWebResourceRequestedFilter": WV_ADD_RESOURCE_FILTER,
    },
    "ICoreWebView2_3": {
        "TrySuspend": WV3_TRY_SUSPEND,
        "Resume": WV3_RESUME,
        "SetVirtualHostNameToFolderMapping": WV3_SET_FOLDER_MAPPING,
    },
    "ICoreWebView2Settings": {
        "put_IsStatusBarEnabled": SET_PUT_STATUS_BAR,
        "put_AreDevToolsEnabled": SET_PUT_DEV_TOOLS,
        "put_AreDefaultContextMenusEnabled": SET_PUT_CONTEXT_MENUS,
        "put_AreHostObjectsAllowed": SET_PUT_HOST_OBJECTS,
        "put_IsZoomControlEnabled": SET_PUT_ZOOM_CONTROL,
    },
    "ICoreWebView2WebMessageReceivedEventArgs": {"get_WebMessageAsJson": MSG_GET_JSON},
    "ICoreWebView2WebResourceRequestedEventArgs": {
        "get_Request": RES_ARGS_GET_REQUEST,
        "put_Response": RES_ARGS_PUT_RESPONSE,
    },
    "ICoreWebView2WebResourceRequest": {"get_Uri": REQ_GET_URI},
}
CHECKED_IIDS = {
    "ICoreWebView2_3": IID_ICoreWebView2_3,
    "ICoreWebView2CreateCoreWebView2EnvironmentCompletedHandler": IID_ENV_COMPLETED,
    "ICoreWebView2CreateCoreWebView2ControllerCompletedHandler": IID_CONTROLLER_COMPLETED,
    "ICoreWebView2WebMessageReceivedEventHandler": IID_MESSAGE_RECEIVED,
    "ICoreWebView2TrySuspendCompletedHandler": IID_TRY_SUSPEND_COMPLETED,
    "ICoreWebView2WebResourceRequestedEventHandler": IID_RESOURCE_REQUESTED,
}
CHECKED_ENUMS = {
    (
        "COREWEBVIEW2_HOST_RESOURCE_ACCESS_KIND",
        "COREWEBVIEW2_HOST_RESOURCE_ACCESS_KIND_DENY_CORS",
    ): (ACCESS_DENY_CORS),
    (
        "COREWEBVIEW2_HOST_RESOURCE_ACCESS_KIND",
        "COREWEBVIEW2_HOST_RESOURCE_ACCESS_KIND_ALLOW",
    ): (ACCESS_ALLOW),
    ("COREWEBVIEW2_WEB_RESOURCE_CONTEXT", "COREWEBVIEW2_WEB_RESOURCE_CONTEXT_DOCUMENT"): (
        CONTEXT_DOCUMENT
    ),
}
