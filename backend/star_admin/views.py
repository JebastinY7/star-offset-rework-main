import json
import logging
import os
import random
import time
import traceback
import mimetypes
from django.core.files.base import ContentFile
from decimal import Decimal, InvalidOperation
from django.utils.timezone import now
from django.db import transaction
from django.db.models import Max
from django.conf import settings as django_settings
from django.core.mail import send_mail
from django.contrib.auth.models import User
from django.contrib.auth import update_session_auth_hash
from .models import PasswordResetOTP
from django.contrib import messages
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login
from .models import Customer, Bill, BillItem, OffersHistory, Setting, MembershipTransaction, LoginAttempt, PointTransaction, Order, StaffActivity, Quotation, QuotationItem, WhatsappMessage, ShopWhatsappMessage, Shop
from django.utils import timezone
from .utils import send_order_complete_message, send_whatsapp_template, send_whatsapp_text, download_whatsapp_media, format_phone
from datetime import timedelta, datetime, date
from openpyxl.styles import Font, Alignment
from django.http import JsonResponse
from django.http import HttpResponse
from openpyxl import Workbook
from django.utils.timezone import localtime
from django.db.models import Q, Sum
from django.core.paginator import Paginator
from django.views.decorators.http import require_POST
from django.db.models.functions import TruncDate, TruncWeek, TruncMonth, TruncYear
from openpyxl.utils import get_column_letter
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.views.decorators.cache import never_cache
from pricing.models import Category, Size, PriceRule, CategoryDiscount, Variant, DigitalCategory, DigitalPrice, DigitalGSM, DigitalProduct, DigitalLamination, DeliveryType
from pricing.code_prices import get_price_rule as get_code_price_rule, get_latest_price_rule
from pricing.code_prices import BILL_BOOK_MEMBER_DISCOUNT, is_bill_book
from django.views.decorators.csrf import csrf_exempt
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.pagesizes import letter, landscape

# Create your views here.
# Admin Login

MAX_ATTEMPTS = 5
BLOCK_MINUTES = 10

def admin_login(request):

    if request.is_staff_subdomain:
        return redirect('/staff-login/')

    if request.user.is_authenticated:
        return redirect('/dashboard/')

    if request.method == "POST":

        email = request.POST.get("email", "").lower().strip()

        password = request.POST.get("password", "")

        if not email or not password:
            return render(request, 'admin_login.html', {
                'error': 'Email and password required'
            })

        user = authenticate(request, username=email, password=password)

        if user and user.is_superuser:

            login(request, user)

            # remember = request.POST.get('remember')

            # if remember:

            #     # 30 mins inactive
            #     request.session.set_expiry(1800)

            # else:

            #     # 10 mins inactive
            #     request.session.set_expiry(600)

            return redirect('/dashboard/')

        return render(request, 'admin_login.html', {
            'error': 'Invalid admin email or password'
        })

    return render(request, 'admin_login.html')

# Staff Login
def staff_login(request):
    if request.is_admin_subdomain:
        return redirect('/')
    if request.user.is_authenticated:
        return redirect('/dashboard/')
    
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")

        if not username or not password:

            return render(request, 'staff_login.html', {
                'error': 'Username and password required'
            })
        
        try:
            existing_user = User.objects.get(username=username, is_staff=True)

            if not existing_user.is_active:

                return render(request, "staff_login.html", {
                    'error': 'Your account has been blocked by admin'
                })
        
        except User.DoesNotExist:

            return render(request, "staff_login.html", {
                'error': 'Invalid username or password'
            })
        
        user = authenticate(request, username=username, password=password)

        if (user and user.is_staff and not user.is_superuser):
            login(request, user)

            # remember = request.POST.get('remember')

            # if remember:

            #     # 30 mins inactive
            #     request.session.set_expiry(1800)

            # else:

            #     # 10 mins inactive
            #     request.session.set_expiry(600)

            return redirect('/dashboard/')
        
        return render(request, "staff_login.html", {
            'error': 'Invalid username or password'
        })
    
    return render(request, "staff_login.html")

# Forgot Password
def forgot_password(request):
    if request.method == "POST":
        email = (request.POST.get("email") or "").lower().strip()

        if not email:
            return render(request, 'forgot.html', {
                'error': 'Please enter your email'
            })

        try:
            user = User.objects.get(email=email)
        except User.DoesNotExist:
            return render(request, 'forgot.html', {
                'success': 'Enter a registered email'
            })
        
        last_otp = PasswordResetOTP.objects.filter(user=user).last()
        if last_otp and timezone.now() - last_otp.created_at < timedelta(seconds=30):
            return render(request, 'forgot.html', {
                'error': 'Please wait before requesting OTP again'
            })
        
        PasswordResetOTP.objects.filter(user=user).delete()
        
        otp = str(random.randint(100000, 999999))
        PasswordResetOTP.objects.create(user=user, otp=otp)

    
        send_mail (
            'Your OTP Code',
            f'Your OTP is {otp}',
            django_settings.EMAIL_HOST_USER,
            [email],
            fail_silently=False
        )
            

        request.session['reset_email'] = email

        return redirect('verify_otp')
    
    return render(request, 'forgot.html')

# OTP Verification

MAX_OTP_ATTEMPTS = 5

def verify_otp(request):
    if request.method == "POST":
        otp = request.POST.get("otp")
        email = request.session.get('reset_email')

        if not email:
            return redirect('/')
        
        try:
            user = User.objects.get(username=email)
        except User.DoesNotExist:
            return redirect('/')
        
        valid_otp = PasswordResetOTP.objects.filter(user=user).last()

        if not valid_otp:
            return render(request, 'verify_otp.html', {
                'error': 'OTP expired. Request new one'
            })
        
        if valid_otp.otp != otp:
            valid_otp.attempts += 1
            valid_otp.save()

            if valid_otp.attempts >= MAX_OTP_ATTEMPTS:
                valid_otp.delete()
                return render(request, 'verify_otp.html', {
                    'error': 'Too many wrong attempts. Request new OTP'
                })
            
            return render(request, 'verify_otp.html', {
                'error': f'Invalid OTP. {MAX_OTP_ATTEMPTS - valid_otp.attempts} attempts left'
            })
        
        valid_otp.delete()
        return redirect('reset_password')
    
    return render(request, 'verify_otp.html')


# Reset Password
def reset_password(request):
    email = request.session.get('reset_email')

    if not email:
        return redirect('/')
    
    try:
        user = User.objects.get(username=email)
    except User.DoesNotExist:
        return redirect('/')
    
    if request.method == "POST":
        password = request.POST.get("password")
        confirm_password = request.POST.get("confirm_password")

        if not password or not confirm_password:
            return render(request, 'reset_password.html', {
                'error': 'All fields are required'
            })
        
        if password != confirm_password:
            return render(request, 'reset_password.html', {
                'error': 'Passwords do not match'
            })
        
        if len(password) < 6:
            return render(request, 'reset_password.html', {
                'error': 'Password must be at least 6 characters'
            })
        
        user.set_password(password)
        user.save()

        if 'reset_email' in request.session:
            del request.session['reset_email']
        
        messages.success(request, "Password updated successfully. Please login")

        return redirect('/')
    
    return render(request, 'reset_password.html')

# Re-send OTP
def resend_otp(request):
    email = request.session.get('reset_email')

    if not email:
        return redirect('forgot_password')
    
    try:
        user = User.objects.get(username=email)
    except User.DoesNotExist:
        return redirect('forgot_password')
    
    last_otp = PasswordResetOTP.objects.filter(user=user).last()
    if last_otp and timezone.now() - last_otp.created_at < timedelta(seconds=30):
        return render(request, 'verify_otp.html', {
            'errorr': 'Please wait 30 seconds before requesting a new OTP'
        })
    
    PasswordResetOTP.objects.filter(user=user).delete()

    otp = str(random.randint(100000, 999999))
    PasswordResetOTP.objects.create(user=user, otp=otp)

    send_mail(
        'Your OTP Code',
        f'Your new OTP is {otp}',
        'shijujs1212@gmail.com',
        [email],
        fail_silently=False
    )

    return redirect('verify_otp')

# Logout
def admin_logout(request):
    logout(request)
    request.session.flush()
    return redirect('admin_login')

# Dashboard
@never_cache
@login_required(login_url='/')
def dashboard(request):
    if request.user.is_staff and not request.user.is_superuser:
        pass

    elif request.user.is_superuser:
        pass

    else:
        logout(request)
        return redirect('/')
        
    today = timezone.now().date()

    total_customers = Customer.objects.count()
    students = Customer.objects.filter(category="Student").count()
    customers = Customer.objects.filter(category="Customer").count()
    shops = Customer.objects.filter(category="Shop").count()

    active_cards = Customer.objects.filter(
        is_member = True,
        expiry_date__gte=today
    ).count()

    expired_cards = Customer.objects.filter(
        is_member = True,
        expiry_date__lt=today
    ).count()

    no_card = Customer.objects.filter(is_member=False).count()

    today = localtime().date()

    today_bills = Bill.objects.filter(bill_date=today)
    today_sales = today_bills.aggregate(Sum('final_amount'))['final_amount__sum'] or 0
    today_bill_count = today_bills.count()
    today_discount = today_bills.aggregate(Sum('discount'))['discount__sum'] or 0


    pending_count = Order.objects.filter(
        status="pending"
    ).count()

    progress_count = Order.objects.filter(
        status="progress"
    ).count()

    completed_count = Order.objects.filter(
        status="completed"
    ).count()

    delivered_count = Order.objects.filter(
        status="delivered"
    ).count()

    overdue_count = Order.objects.filter(
        delivery_date__lt=today
    ).exclude(
        status__in=["delivered", "cancelled"]
    ).count()

    # today_points = PointTransaction.objects.filter(
    #     type='redeem',
    #     date__date=today
    # ).aggregate(Sum('points_used'))['points_used__sum'] or 0

    today_due = Bill.objects.filter(
        bill_date=today,
        due_amount__gt = 0
    ).aggregate(total=Sum("due_amount"))["total"] or 0
    
    recent_bills = Bill.objects.select_related('customer').order_by('-id')[:5]

    recent_customers = Customer.objects.order_by('-id')[:5]

    upcoming = today + timedelta(days = 5)

    expiring_customers = Customer.objects.filter(
        is_member = True,
        expiry_date__range=[today, today+timedelta(days=5)]
    )

    recent_due_customers = Customer.objects.filter(
        due_amount__gt=0
    ).order_by('-id')[:5]

    for c in expiring_customers:
        c.days_left = (c.expiry_date - today).days

    return render(request, 'dashboard.html', {
        'total_customers': total_customers,
        'students': students,
        'customers': customers,
        'shops': shops,

        'active_cards': active_cards,
        'expired_cards': expired_cards,
        'no_card': no_card,

        'today_sales': today_sales,
        'today_bill_count': today_bill_count,
        'today_discount': today_discount,
        'today_due': today_due,

        'pending_count': pending_count,
        'progress_count': progress_count,
        'completed_count': completed_count,
        'delivered_count': delivered_count,
        'overdue_count': overdue_count,

        'recent_bills': recent_bills,
        'recent_customers': recent_customers,
        'expiring_customers': expiring_customers,
        'recent_due_customers': recent_due_customers,
    })

@login_required
def customers_list(request):
    customers = Customer.objects.all().order_by('-id')
    settings = Setting.objects.first()

    setting = Setting.objects.first()

    search = request.GET.get("search") or ""
    category = request.GET.get("category") or ""
    user_type = request.GET.get("type") or ""

    if search:
        customers = customers.filter(
           Q(name__icontains=search) |
           Q(phone__icontains=search)
        )

    if category and category != "All":
        customers = customers.filter(category=category)
    
    if user_type == "member":
        customers = customers.filter(is_member=True)
    elif user_type == "non":
        customers = customers.filter(is_member=False)
    
    query_params = request.GET.copy()

    if 'page' in query_params:
        query_params.pop('page')

    query_string = query_params.urlencode()

    paginator = Paginator(customers, 8)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    

    return render(request, 'customers.html', {
        'page_obj': page_obj,
        'today': timezone.now().date(),
        'default_fee': settings.renewal_fee if settings else 0,
        'search': search,
        'category': category,
        'user_type': user_type,
        'query_string': query_string,
        "setting": setting,
    })

@login_required
def add_customer(request):
    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        phone = request.POST.get("phone", "").strip()
        category = request.POST.get("category")
        is_member = request.POST.get("is_member") == "on"
        member_id = request.POST.get("member_id", "").strip()

        join_date = request.POST.get("join_date")
        expiry_date = request.POST.get("expiry_date")

        if not name:
            messages.error(request, "Name is required")
            return render(request, 'add_customer.html')

        if not phone:
            messages.error(request, "Phone number is required")
            return render(request, 'add_customer.html')

        if Customer.objects.filter(phone=phone).exists():
            messages.error(request, "Phone number already exists")
            return render(request, 'add_customer.html')

        if is_member:
            if not member_id:
                messages.error(request, "Membership ID is required")
                return render(request, 'add_customer.html')
            
            if Customer.objects.filter(member_id=member_id).exists():
                messages.error(request, "Membership ID already exists")
                return render(request, 'add_customer.html')
    
            try:
                join_date = datetime.strptime(join_date, "%d-%m-%Y").date()
                expiry_date = datetime.strptime(expiry_date, "%d-%m-%Y").date()
            except:
                messages.error(request, "Invalid date format")
                return render(request, 'add_customer.html')
        else:
            member_id = None
            join_date = None
            expiry_date = None

        Customer.objects.create(
            name=name,
            phone=phone,
            category=category,
            is_member=is_member,
            member_id=member_id,
            join_date=join_date,
            expiry_date=expiry_date
        )

        messages.success(request, "Customer added successfully")
        return redirect('/customers/')
    
    return render(request, 'add_customer.html')

@login_required
def edit_customer(request, id):
    customer = get_object_or_404(Customer, id=id)

    if request.method == "POST":
        name = request.POST.get("name")
        phone = request.POST.get("phone")
        category = request.POST.get("category")
        is_member = request.POST.get("is_member") == "on"
        member_id = request.POST.get("member_id")
        join_date = request.POST.get("join_date")
        expiry_date = request.POST.get("expiry_date")

        customer.name = name
        customer.phone = phone
        customer.category = category
        customer.is_member = is_member

        if Customer.objects.exclude(id=customer.id).filter(phone=phone).exists():
            messages.error(request, "Phone already exists")
            return render(request, 'edit_customer.html', {'customer': customer})

        if is_member:
            if not member_id:
                messages.error(request, "Membership ID is required")
                return render(request, 'edit_customer.html', {'customer': customer})
            
            if Customer.objects.exclude(id=customer.id).filter(member_id=member_id).exists():
                messages.error(request, "Membership ID already exists")
                return render(request, 'edit_customer.html', {'customer': customer})
            
            try:
                customer.join_date = datetime.strptime(join_date, "%d-%m-%Y").date()
                customer.expiry_date = datetime.strptime(expiry_date, "%d-%m-%Y").date()
            except:
                messages.error(request, "Invalid date format")
                return render(request, 'edit_customer.html', {'customer': customer})
            
            customer.member_id = member_id
        else:
            customer.member_id = None
            customer.join_date = None
            customer.expiry_date = None

        customer.save()

        messages.success(request, "Customer updated successfully")
        return redirect('/customers/')
    
    return render(request, 'edit_customer.html', {'customer': customer})

@login_required
@require_POST
def delete_customer(request, id):
    if not request.user.is_superuser:
        return render(request, '403.html', status=403)
    
    customer = get_object_or_404(Customer, id=id)
    customer.delete()
    messages.success(request, "Customer deleted successfully")
    return redirect('/customers/')


@login_required
def search_customer(request):
    phone = request.GET.get("phone")

    try:
        customer = Customer.objects.get(phone=phone)

        return JsonResponse  ({
            "id": customer.id,
            "name": customer.name,
            "category": customer.category,
            "is_member": customer.is_member,
            "member_id": customer.member_id,
            "due_amount": float(customer.due_amount),
            "points": customer.points
        })
        
    except Customer.DoesNotExist:
        print("not found")
        return JsonResponse({"error": "not found"})

@login_required
def live_search_customers(request):
    query = request.GET.get("q", "")

    customers = Customer.objects.filter(
        Q(name__icontains=query) |
        Q(phone__startswith=query)
    )[:5]
    

    data = [
        {
            "id": c.id,
            "name": c.name,
            "phone": c.phone,
            "is_member": c.is_member,
            "member_id": c.member_id,
            "points": c.points,
            "category": c.category,
            "due_amount": float(c.due_amount),
            "expiry_date": c.expiry_date.strftime("%Y-%m-%d") if c.expiry_date else None
        }
        for c in customers
    ]

    return JsonResponse({"customers": data})

@login_required
def invoice(request, bill_id):
    bill = get_object_or_404(Bill, id=bill_id)
    items = BillItem.objects.filter(bill=bill)

    return render(request, 'invoice.html', {
        'bill': bill,
        'items': items,
    })

@login_required
def billing_system(request):
    bill_id = request.GET.get("bill_id")
    order_id = request.GET.get("order_id")

    bill = None
    items = []

    selected_order = None
    order_items = []

    prepared_items = []

    categories = Category.objects.all()

    digital_categories = DigitalCategory.objects.all()

    delivery_types = DeliveryType.objects.all()

    advance_paid = 0

    if selected_order:
        advance_paid = selected_order.advance_paid or 0

    # Customer's due before the bill being edited (saved on the bill)
    edit_previous_due = Decimal('0')

    if bill_id:
        bill = get_object_or_404(Bill, id=bill_id)
        items = BillItem.objects.filter(bill=bill)

        edit_previous_due = bill.previous_due
    
    if order_id:
        selected_order = get_object_or_404(Order, id=order_id)
        order_items = OrderItem.objects.filter(order=selected_order)

        customer = selected_order.customer

        for item in order_items:

            discount = Decimal('0')

            if item.category:

                rule = get_code_price_rule(
                    item.category.name if item.category else None,
                    item.size.name if item.size else None,
                    item.variant.name if item.variant else None,
                    item.qty,
                )

                # Bill Book: active Customer members only
                if (is_bill_book(item.category.name)
                        and customer.category.lower() == "customer"):

                    if (customer.is_member and customer.expiry_date
                            and customer.expiry_date >= timezone.localdate()):
                        discount = (
                            item.total *
                            Decimal(str(BILL_BOOK_MEMBER_DISCOUNT))
                        ) / 100

                elif rule:

                    # Shop discount
                    if customer.category.lower() == "shop":

                        discount = (
                            item.total *
                            Decimal(str(rule.shop_discount or 0))
                        ) / 100

                    # Customer member discount
                    elif customer.category.lower() == "customer" and customer.is_member:

                        discount = (
                            item.total *
                            Decimal(str(rule.cs_discount or 0))
                        ) / 100
            
            else:
                digital_rule = DigitalPrice.objects.filter(
                    lamination=item.digital_lamination,
                    side=item.side,
                    min_qty__lte=item.qty
                ).filter(
                    Q(max_qty__gte=item.qty) |
                    Q(max_qty__isnull=True)
                ).order_by('-min_qty').first()

                if digital_rule:
                    if (customer.category.lower() == "customer" and customer.is_member):

                        discount = (
                            item.total *
                            Decimal(
                                str(
                                    digital_rule.customer_discount or 0
                                )
                            )
                        ) / 100

                    else:
                        discount = Decimal('0')

            final_total = item.total - discount

            prepared_items.append({
                "billing_type": ("digital print" if item.digital_category else "normal print"),
                "category": item.category.name if item.category else item.digital_category.name,
                "size": item.size.name if item.size else item.digital_gsm.name,
                "side": item.side,
                "side_name": item.side_name,
                "variant": item.variant.name if item.variant else item.digital_product.name,
                "category_id": item.category.id if item.category else item.digital_category.id,
                "size_id": item.size.id if item.size else item.digital_gsm.id,
                "variant_id": item.variant.id if item.variant else item.digital_product.id,
                "qty": item.qty,
                "price": item.price,
                "discount": discount,
                "extra_charge": 0,
                "total": final_total,
                "delivery_type_id": (
                    item.digital_price.delivery_type.id
                    if getattr(item, "digital_price", None)
                    else ""
                ),
                "lamination_id": item.digital_lamination.id if item.digital_lamination else "",
    "delivery_type_id": item.delivery_type.id if item.delivery_type else "",

    "lamination_name": item.digital_lamination.name if item.digital_lamination else "",
    "delivery_type_name": item.delivery_type.name if item.delivery_type else "",
            })

    return render(request, 'billing.html', {
        'bill': bill,
        'items': items,
        'selected_order': selected_order,
        'order_items': order_items,
        'prepared_items': prepared_items,
        'advance_paid': advance_paid,
        'categories': categories,
        'digital_categories': digital_categories,
        'delivery_types': delivery_types,
        'edit_previous_due': edit_previous_due,
    })

def get_digital_price(request):

    lamination_id = request.GET.get("lamination_id")

    side = request.GET.get("side")

    qty = int(request.GET.get("qty", 0))

    delivery_type_id = request.GET.get("delivery_type")

    price = DigitalPrice.objects.filter(
        lamination_id=lamination_id,
        side=side,
        delivery_type_id=delivery_type_id,
        min_qty__lte=qty
    ).filter(
        Q(max_qty__gte=qty) |
        Q(max_qty__isnull=True)
    ).order_by("-min_qty").first()

    if not price:
        return JsonResponse({
            "success": False
        })

    return JsonResponse({

        "success": True,

        "shop_rate": float(price.shop_rate),

        "customer_rate": float(price.customer_rate),

        "customer_discount": float(price.customer_discount),
    })


@login_required
def get_digital_gsm(request):

    category_id = request.GET.get("category_id")

    # prevent crash
    if not category_id or category_id == "undefined":
        return JsonResponse({
            "gsms": []
        })

    gsms = DigitalGSM.objects.filter(
        category_id=category_id
    ).values("id", "name")

    return JsonResponse({
        "gsms": list(gsms)
    })

@login_required
def get_digital_products(request):

    gsm_id = request.GET.get("gsm_id")

    products = DigitalProduct.objects.filter(
        gsm_id=gsm_id
    ).distinct()

    product_data = []

    for product in products:

        laminations = DigitalLamination.objects.filter(
            product=product
        )

        lamination_list = []

        for lamination in laminations:

            lamination_list.append({
                "id": lamination.id,
                "name": lamination.name
            })

        product_data.append({
            "id": product.id,
            "name": product.name,
            "laminations": lamination_list
        })

    return JsonResponse({
        "products": product_data
    })

@login_required
def get_digital_laminations(request):

    product_id = request.GET.get("product_id")

    laminations = DigitalLamination.objects.filter(
        product_id=product_id
    ).distinct()

    data = []

    for lamination in laminations:

        data.append({
            "id": lamination.id,
            "name": lamination.name
        })

    return JsonResponse({
        "laminations": data
    })


@login_required
def bill_history(request):
    query = request.GET.get('q')

    bills = Bill.objects.select_related('customer').order_by('-bill_number') #-id

    if query:
        bills = bills.filter(
            Q(customer__name__icontains=query) |
            Q(bill_no__icontains=query)
        )
    
    query_params = request.GET.copy()

    if 'page' in query_params:
        query_params.pop('page')

    query_string = query_params.urlencode()
    
    paginator = Paginator(bills, 9)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    return render(request, 'bill_history.html', {
        'page_obj': page_obj,
        'query_string':query_string
    })

@login_required
@require_POST
def delete_bill(request, id):
    if not request.user.is_superuser:
        return render(request, '403.html', status=403)
    
    bill = get_object_or_404(Bill, id=id)
    bill.delete()
    messages.success(request, "Bill deleted successfully")
    page = request.GET.get("page", 1)
    return redirect(f'/history/?page={page}')

@login_required
@require_POST
def delete_order_history(request, id):

    if not request.user.is_superuser:
        return render(request, '403.html', status=403)
    
    bill = get_object_or_404(Bill, id=id)

    bill.delete()

    messages.success(request, "Order history deleted successfully")

    page = request.GET.get("page", 1)

    return redirect(f'/order-history/?page={page}')

@login_required
def reports(request):
    if not request.user.is_superuser:
        return render(request, '403.html', status=403)
    
    bills = Bill.objects.select_related('customer')

    
    category = request.GET.get('category')
    member_type = request.GET.get("member_type")
    date_range = request.GET.get("date_range")

    today = timezone.now().date()

    start = None
    end = None

    if date_range:
        dates = [d.strip() for d in date_range.split(" to ")]

        if len(dates) == 2:

            start = datetime.strptime(dates[0], "%Y-%m-%d").date()

            end = datetime.strptime(dates[1], "%Y-%m-%d").date()

        elif len(dates) == 1 and dates[0]:

            start = datetime.strptime(dates[0], "%Y-%m-%d").date()

            end = start

            

    else:
        start = today - timedelta(days=6)
        end = today


    bills = bills.filter(bill_date__range=[start, end])

    if category and category != "all":
        bills = bills.filter(customer__category=category)

    
    if member_type == "member":
        bills = bills.filter(customer__is_member=True)
    
    elif member_type == "non_member":
        bills = bills.filter(customer__is_member=False)

    diff = (end - start).days

    if diff <= 7:
        group = TruncDate('bill_date')
        label_format = "%d %b"

    elif diff <= 31:
        group = TruncDate('bill_date')
        label_format = "%d %b"

    elif diff <= 365:
        group = TruncMonth('bill_date')
        label_format = "%d %Y"

    else:
        group = TruncDate('bill_date')
        label_format = "%b %Y"


    total_sales = bills.aggregate(Sum('final_amount'))['final_amount__sum'] or 0
    total_bills = bills.count()
    total_customers = bills.values('customer').distinct().count()
    total_discount = bills.aggregate(Sum('discount'))['discount__sum'] or 0
    total_due = bills.aggregate(Sum('due_amount'))['due_amount__sum'] or 0


    daily_data = (
        bills
        .values('bill_date')
        .annotate(total=Sum('final_amount'))
        .order_by('bill_date')
    )

    highest_day = daily_data.order_by('-total').first()
    lowest_day = daily_data.order_by('total').first()


    # chart_data = (
    #     bills
    #     .annotate(period=group)
    #     .values('period')
    #     .annotate(total=Sum('final_amount'))
    #     .order_by('period')
    # )

    # labels = [item['period'].strftime(label_format) for item in chart_data if item['period']]
    # data = [float(item['total']) for item in chart_data]

    chart_data = (
    bills
    .annotate(period=group)
    .values('period')
    .annotate(total=Sum('final_amount'))
    .order_by('period')
)

    from collections import OrderedDict
    chart_map = {
        item["period"]: float(item["total"])
        for item in chart_data
        if item["period"]
    }

    labels = []
    data = []

    if diff <= 31:
        current = start
        while current <= end:
            labels.append(current.strftime(label_format))
            data.append(chart_map.get(current, 0))
            current += timedelta(days=1)
    
    elif diff <= 365:
        current = date(start.year, start.month, 1)
        while current <= end:
            labels.append(current.strftime("%b %Y"))
            data.append(chart_map.get(current, 0))

            if current.month == 12:
                current = date(current.year + 1, 1, 1)
            else:
                current = date(current.year, current.month + 1, 1)
    
    else:
        current = start
        while current <= end:
            labels.append(current.strftime(label_format))
            data.append(chart_map.get(current, 0))
            current += timedelta(days=30)

    top_customer = (
        bills
        .values('customer__name')
        .annotate(total=Sum('final_amount'))
        .order_by('-total')
        .first()
    )
    bills = bills.order_by('-bill_date')

    paginator = Paginator(bills, 14)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    query_params = request.GET.copy()
    if 'page' in query_params:
        query_params.pop('page')

    query_string = query_params.urlencode() 

    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return render(request, 'partials/report_table.html', {
            'page_obj': page_obj,
            'query_params': query_params,
    })

    return render(request, 'reports.html', {
        'page_obj': page_obj,
        'total_sales': total_sales,
        'total_bills': total_bills,
        'total_customers': total_customers,
        'total_due': total_due,
        'total_discount': total_discount,
        'chart_labels': json.dumps(labels),
        'chart_data': json.dumps(data),
        'highest_day': highest_day,
        'lowest_day': lowest_day,
        'top_customer': top_customer,
        'start_date': start,
        'end_date': end,
        'query_params': query_string,
    })

#Membership
@login_required
def delete_membership(request, id):
    if not request.user.is_superuser:
        return render(request, '403.html', status=403)
    
    membership = get_object_or_404(MembershipTransaction, id=id)

    if request.method == "POST":
        membership.customer.is_member = False
        membership.customer.save()

        membership.delete()

        messages.success(request, "Membership deleted and customer membership removed successfully")
    
    page = request.GET.get("page", 1)
    return redirect(f'/membership-history/?page={page}')

@login_required
def offers(request):
    if not request.user.is_superuser:
        return render(request, '403.html', status=403)
    
    if request.method == "POST":
        title = request.POST.get("title")
        message_text = request.POST.get("message")
        group = request.POST.get("group", "all")
        category = request.POST.get("category", "all")

        if not title or not message_text:
            messages.error(request, "Title and Message required")
            return redirect('offers')

        customers = Customer.objects.all()

        if group == "members":
            customers = customers.filter(is_member=True)
        elif group == "non_members":
            customers = customers.filter(is_member=False)

        if category != "all":
            category_map = {
                "student": "Student",
                "customer": "Customer",
                "shop": "Shop",
            }
            if category in category_map:
                customers = customers.filter(
                    category__iexact=category_map[category]
                )

        customers = customers.exclude(phone__isnull=True).exclude(phone="")

        success = 0
        failed = 0
        
        # count = customers.count()

        clean_message = f"{title} - {message_text}".replace("\n", " ").strip()
        shop_number = request.POST.get("shop_number")

        for customer in customers:
            try:
                phone = customer.phone

                response = send_whatsapp_template(
                    phone=phone,
                    customer_name=customer.name,
                    offer_message=clean_message,
                    shop_number=shop_number
                )

                time.sleep(1)

                if response.get("messages"):
                    success += 1
                else:
                    failed += 1
                    print("Whatsapp failed", response)

            except Exception as e:
                print("Error:", e)
                failed += 1

        OffersHistory.objects.create(
            title=title,
            message=message_text,
            group=group,
            category=category,
            total_sent=success
        )

        messages.success(
            request, 
            f"Offer sent ✅ Success: {success}, Failed: {failed} "
        )

        return redirect('offers')

    return render(request, 'offers.html')


@login_required
def offer_history(request):
    if not request.user.is_superuser:
        return render(request, '403.html', status=403)
    
    query = request.GET.get("q")

    offers = OffersHistory.objects.all().order_by('-id')

    if query:
        offers = offers.filter(
            Q(title__icontains=query) 
        )
    
    query_params = request.GET.copy()

    if 'page' in query_params:
        query_params.pop('page')

    query_string = query_params.urlencode()

    paginator = Paginator(offers, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    return render(request, 'offer_history.html', { 
        'page_obj': page_obj,
        'query_string': query_string
    })

@login_required
@require_POST
def delete_offer(request, id):
    if not request.user.is_superuser:
        return render(request, '403.html', status=403)
    
    offer = get_object_or_404(OffersHistory, id=id)
    offer.delete()
    messages.success(request, "Offer deleted successfully")

    page = request.GET.get("page", 1)
    return redirect(f'/offer-history/?page={page}')

@login_required
def settings(request):
    if not request.user.is_superuser:
        return render(request, '403.html', status=403)
    
    setting = Setting.objects.first()

    if not setting:
        setting = Setting.objects.create(
            # points_per_rupee = 1,
            # max_redeem_percent = 50,
            membership_validity_days = 365,
            renewal_fee = 0,
            shop_renewal_fee = 0
        )
    
    staffs = User.objects.filter(
        is_staff=True,
        is_superuser=False
    )

    if request.method == "POST":
        form_type = request.POST.get("form_type")

        if form_type == "points":
            setting.points_per_rupee = request.POST.get("points_per_rupee")
            setting.max_redeem_percent = request.POST.get("max_redeem_percent")

            setting.save()
            messages.success(request, "Points settings updated")

        elif form_type == "membership":
            setting.membership_validity_days = request.POST.get("membership_validity_days")
            setting.renewal_fee = request.POST.get("renewal_fee")
            setting.shop_renewal_fee = request.POST.get("shop_renewal_fee")

            setting.save()
            messages.success(request, "Settings updated successfully")
        
        elif form_type == "admin_password":
            current_password = request.POST.get("current_password")
            new_password = request.POST.get("new_password")
            confirm_password = request.POST.get("confirm_password")

            if not request.user.check_password(current_password):
                messages.error(request, "Current password incorrect")

            elif new_password != confirm_password:
                messages.error(request, "Passwords do not match")
            
            else:
                request.user.set_password(new_password)
                request.user.save()

                update_session_auth_hash(request, request.user)

                messages.success(request, "Password updated successfully")
            
        elif form_type == "staff_create":
            username = request.POST.get(
                "staff_username", ""
            ).strip()
            password = request.POST.get("staff_password", "")

            if not username or not password:

                messages.error(request, "Username and password required")
            
            elif User.objects.filter(username=username).exists():
                messages.error(request, "Username already exists")
            
            else:
                User.objects.create_user(
                    username=username,
                    password=password,
                    is_staff=True
                )
                messages.success(request, "Staff Created successfully")
        
        elif form_type == "change_staff_password":
            staff_id = request.POST.get("staff_id")
            new_staff_password = request.POST.get("new_password")

            staff = get_object_or_404(User, id=staff_id, is_staff=True, is_superuser=False)

            staff.set_password(new_staff_password)
            staff.save()

            messages.success(request, "Staff password updated")

        return redirect('settings')
    
    online_users = []

    for staff in staffs:
        try:
            activity = StaffActivity.objects.get(user=staff)

            is_online = (now() - activity.last_seen) < timedelta(minutes=5)
        except:
            is_online = False

        online_users.append({
            "staff": staff,
            "is_online": is_online
        })
    
    return render(request, 'settings.html', { 
        'setting': setting,
        'staffs': staffs,
        'online_users': online_users
    })

def delete_staff(request, staff_id):

    if not request.user.is_superuser:
        return render(request, '403.html', status=403)

    staff = get_object_or_404(
        User,
        id=staff_id,
        is_staff=True,
        is_superuser=False
    )

    staff.delete()

    messages.success(request, "Staff deleted successfully")

    return redirect('settings')

@login_required
def toggle_staff(request, id):

    if not request.user.is_superuser:
        return render(request, '403.html', status=403)

    staff = get_object_or_404(
        User,
        id=id,
        is_staff=True
    )

    staff.is_active = not staff.is_active

    staff.save()

    return redirect('settings')


def custom_round_amount(amount):
    whole = int(amount)
    decimal = amount - whole

    if decimal < 0.5:
        return whole

    return whole + 1

@login_required
@transaction.atomic
def save_bill(request):
    if request.method == "POST":

        bill_id = request.POST.get('bill_id')
        

        customer_id = request.POST.get("customer_id")
        items_data = request.POST.get("items_data")

        if not customer_id:
            messages.error(request, "Customer not selected")
            return redirect('/billing/')
        
        if not items_data:
            messages.error(request, "No items added")
            return redirect('/billing/')

        items = json.loads(items_data)

        if len(items) == 0:
            messages.error(request, "No items added")
            return redirect('/billing/')

        # Lock the customer row so two bills saved at the same moment
        # cannot overwrite each other's due balance.
        customer = get_object_or_404(
            Customer.objects.select_for_update(), id=customer_id
        )

        today = timezone.now().date()

        customer_type = "Customer"

        if customer.category.lower() == "shop":
            customer_type = "Shop"
        
        elif (
            customer.category.lower() != "shop" and
            customer.is_member and
            customer.expiry_date and
            customer.expiry_date >= today
        ):
            customer_type = "Member"

        # gross_total = sum(Decimal(str(item['total'])) for item in items)

        gross_total = sum(
            (
                Decimal(str(item['total'])) -
                Decimal(str(item.get('extraCharge', 0)))  + 
                Decimal(str(item.get('discount', 0)))
            ) 
            for item in items
        )

        item_discount_total = sum(Decimal(str(item.get('discount', 0))) for item in items)
        extra_discount = Decimal(request.POST.get("extraDiscount") or 0)

        if customer_type == "Shop":
            total_discount = item_discount_total + extra_discount
        
        elif customer_type == "Member":
            total_discount = item_discount_total + extra_discount
        
        else:
            total_discount = extra_discount

        points = 0

        total_extra_charge = sum(Decimal(str(item.get("extraCharge", 0))) for item in items)

        # ------------------------------------------------------------------
        # DUE CALCULATION
        #
        #   customer due after this bill =
        #       (due the customer had BEFORE this bill)
        #       - (old due paid on this bill)
        #       + (unpaid part of this bill)
        #
        # Every bill keeps three numbers so the invoice can show them:
        #   previous_due -> customer's due before this bill
        #   current_due  -> unpaid part of this bill only
        #   due_amount   -> total due after this bill (previous + current)
        # ------------------------------------------------------------------
        bill = None
        later_change = Decimal('0')

        if bill_id:
            bill = get_object_or_404(Bill, id=int(bill_id))

            if bill.customer_id == customer.id:
                bill_owner = customer

                # Due the customer had before this bill (saved on the bill)
                previous_due = bill.previous_due

                # Anything that happened AFTER this bill (newer bills,
                # Pay Due payments) is kept as it is
                later_change = customer.due_amount - bill.due_amount
            else:
                # Bill moved to another customer
                bill_owner = Customer.objects.select_for_update().get(id=bill.customer_id)

                previous_due = customer.due_amount

            # Undo old points
            for t in PointTransaction.objects.filter(bill=bill):
                if t.type == 'redeem':
                    bill_owner.points += t.points_used
                elif t.type == 'earn':
                    bill_owner.points -= t.points_added

            PointTransaction.objects.filter(bill=bill).delete()

            if bill_owner.id != customer.id:
                # give the old customer back what this bill added to his due
                bill_owner.due_amount = max(
                    bill_owner.due_amount - (bill.due_amount - bill.previous_due),
                    Decimal('0')
                )
                bill_owner.save()
        else:
            previous_due = customer.due_amount

        old_due_payment = Decimal(request.POST.get("old_due_payment") or 0)
        old_due_payment = max(min(old_due_payment, previous_due), Decimal('0'))

        remaining_old_due = previous_due - old_due_payment

        # No discount while old due is still pending (same rule as billing screen)
        if remaining_old_due > 0:
            for item in items:
                item_gross = (
                    Decimal(str(item['total'])) -
                    Decimal(str(item.get('extraCharge', 0))) +
                    Decimal(str(item.get('discount', 0)))
                )
                item['discount'] = 0
                item['total'] = item_gross + Decimal(str(item.get('extraCharge', 0)))

            total_discount = extra_discount

        raw_final = max(gross_total - total_discount + total_extra_charge - Decimal(points), Decimal('0'))

        final = Decimal(custom_round_amount(raw_final))

        paid_raw = request.POST.get("paid_amount", "").strip()

        if paid_raw == "":
            paid_amount = Decimal('0')
        else:
            paid_amount = Decimal(paid_raw)

        # paid_amount is the payment for THIS bill, old due payment is separate
        current_due = max(final - paid_amount, Decimal('0'))

        # total due = old due still pending + this bill's unpaid part
        due_amount = current_due + remaining_old_due

        customer.due_amount = max(due_amount + later_change, Decimal('0'))

        if paid_amount >= final:
            payment_status = "paid"
        elif paid_amount > 0:
            payment_status = "partial"
        else:
            payment_status = "due"

        if bill:

            bill.customer = customer
            bill.gross_total = gross_total
            bill.extra_charge_total=total_extra_charge
            bill.total_amount = gross_total - total_discount + total_extra_charge
            bill.discount = total_discount
            bill.points_used = points
            bill.final_amount = final
            bill.paid_amount = paid_amount
            bill.old_due_paid = old_due_payment
            bill.previous_due = previous_due
            bill.current_due = current_due
            bill.due_amount = due_amount
            bill.payment_status = payment_status
            # bill.bill_date = timezone.now()
            bill.save()

            # delete old items
            bill.billitem_set.all().delete()
        
        else:
            next_number = (
                Bill.objects.aggregate(
                    max_no=Max('bill_number')
                )['max_no'] or 0
            ) + 1

            order_id = request.POST.get("order_id")

            order = None

            if order_id:
                order = Order.objects.get(id=order_id)


            bill = Bill.objects.create(
                bill_no=f"B{next_number}",
                bill_number=next_number,
                customer=customer,
                order=order,
                gross_total=gross_total,
                extra_charge_total=total_extra_charge,
                total_amount=gross_total - total_discount + total_extra_charge,
                discount=total_discount,
                points_used=points,
                paid_amount = paid_amount,
                due_amount = due_amount,
                previous_due=previous_due,
                current_due=current_due,
                payment_status = payment_status,
                final_amount=final,
                old_due_paid=old_due_payment,
                bill_date=timezone.now()
            )

            

            if order:
                order = Order.objects.get(id=order_id)
                order.is_billed = True
                order.total_amount = final
                order.advance_paid = paid_amount
                order.due_amount = current_due
                # Optional:
                # order.status = "delivered"

                order.save()


        for item in items:
            print("ITEM:", item)
            billing_type = item.get("billingType")
            print("TYPE:", billing_type)

            manual_name = ""

            if item.get("billingType") == "manual":
                manual_name = item.get("name")

                BillItem.objects.create(
                    bill=bill,
                    service_name=manual_name,
                    manual_name=manual_name,

                    category_id=item.get("categoryId") or None,
                    size_id=item.get("sizeId") or None,
                    variant_id=item.get("variantId") or None,

                    qty=item.get("qty"),
                    price=item.get("price"),
                    total=item.get("total"),

                    discount=item.get("discount", 0),
                    extra_charge=item.get("extraCharge", 0),
                    extra_purpose=item.get("extraPurpose", ""),

                    
                )

            # NORMAL PRINT
            
            elif billing_type == "normal print":

                BillItem.objects.create(

                    bill=bill,

                    service_name=item['name'],

                    category_id=item.get('categoryId') or None,

                    size_id=item.get('sizeId') or None,

                    variant_id=item.get('variantId') or None,

                    qty=item['qty'],

                    job=item.get('job', 1),

                    price=item['price'],

                    discount=item['discount'],

                    extra_charge=item.get("extraCharge", 0),

                    extra_purpose=item.get("extraPurpose", ""),

                    total=item['total'],
                )

           
            # DIGITAL PRINT
          
            elif billing_type == "digital print":
                service_name = item.get('name', '')

                service_name = " - ".join(
                    service_name.split(" - ")[:-1]
                )

                BillItem.objects.create(
                    bill=bill,
                    service_name=service_name,

                    digital_category_id=item.get("categoryId") or None,
                    digital_gsm_id=item.get("sizeId") or None,
                    digital_product_id=item.get("variantId") or None,

                    digital_lamination_id=item.get("laminationId") or None,
                    delivery_type_id=item.get("deliveryTypeId") or None,

                    side=item.get("side"),
                    side_name=item.get("sideName"),

                    qty=item.get("qty"),
                    job=item.get("job", 1),
                    price=item.get("price"),
                    discount=item.get("discount", 0),
                    extra_charge=item.get("extraCharge", 0),
                    extra_purpose=item.get("extraPurpose", ""),
                    total=item.get("total"),
                )

        # customer.points = max(customer.points - points, 0)

        today = timezone.now().date()

        is_active_member = (customer_type == "Member")

        if is_active_member and points > 0:
            customer.points -= points

            PointTransaction.objects.create(
                customer=customer,
                bill=bill,
                points_used=int(points),
                type='redeem'
            )
        else:
            points = 0

        if is_active_member and due_amount <= 0 and customer.due_amount <= 0:
            earned_points = 0

            customer.points += earned_points

            if earned_points > 0:
                PointTransaction.objects.create(
                    customer=customer,
                    bill=bill,
                    points_added=earned_points,
                    type='earn'
                )
        else:
            earned_points = 0

        customer.save()
        
        page = request.POST.get("return_page", "")
        from_history = request.POST.get("from_history", "")

        redirect_url = f"/invoice/{bill.id}/"

        params = []

        if page:
            params.append(f"return_page={page}")

        if from_history:
            params.append("from_history=1")

        params.append(f"highlight={bill.id}")

        if params:
            redirect_url += "?" + "&".join(params)

        return redirect(redirect_url)
        

    return redirect('/billing/')

# Due
@login_required
def clear_due(request, customer_id):
    customer = get_object_or_404(Customer, id=customer_id)

    if request.method == "POST":
        amount = Decimal(request.POST.get("amount") or 0)

        customer.due_amount = max(customer.due_amount - amount, Decimal('0'))
        customer.save()

        messages.success(request, "Due updated successfully")
    
    return redirect('/customers/')

@login_required
def renew_membership(request, id):
    customer = Customer.objects.get(id=id)

    if request.method == "POST":
        payment_method = request.POST.get("payment_method")

        settings = Setting.objects.first()
        days = settings.membership_validity_days

        if customer.category and customer.category.strip().lower() == "shop":
            amount = settings.shop_renewal_fee
        else:
            amount = settings.renewal_fee

            # if customer.category.strip().lower() == "shop":
            #     customer.category = "Customer"

        start = timezone.now().date()
        end = start + timedelta(days=days)

        customer.is_member = True
        customer.join_date = start
        customer.expiry_date = end
        customer.save()

        MembershipTransaction.objects.create(
            customer=customer,
            type='renewal',
            amount = amount,
            payment_method = payment_method,
            start_date = start,
            end_date = end
        )

    return redirect('membership_history')



# Download Excel
@login_required
def download_report(request):
    if not request.user.is_superuser:
        return render(request, '403.html', status=403)
    
    bills = Bill.objects.select_related('customer')

    category = request.GET.get('category')
    member_type = request.GET.get('member_type')
    date_range = request.GET.get("date_range")

    today = timezone.now().date()

    start = None
    end = None

    if date_range:
        dates = [d.strip() for d in date_range.split(" to ")]

        if len(dates) == 2:

            start = datetime.strptime(dates[0], "%Y-%m-%d").date()

            end = datetime.strptime(dates[1], "%Y-%m-%d").date()

        elif len(dates) == 1 and dates[0]:

            start = datetime.strptime(dates[0], "%Y-%m-%d").date()

            end = start

    if not start and not end:
        start = today - timedelta(days=6)
        end = today

    bills = bills.filter(bill_date__range=[start, end])

    if category and category != "all":
        bills = bills.filter(customer__category=category)

    if member_type == "member":
        bills = bills.filter(customer__is_member=True)
    elif member_type == "non_member":
        bills = bills.filter(customer__is_member=False)

    wb = Workbook()
    ws = wb.active
    ws.title = "Report"

    bold = Font(bold=True)
    center = Alignment(horizontal="center")

    ws.merge_cells("A1:H1")
    ws["A1"] = "Cinta Print"
    ws["A1"].font = Font(size=14, bold=True)
    ws["A1"].alignment = center

    ws.merge_cells("A3:H3")
    if start and end:
        ws["A3"] = f"From {start} To {end}"
    else:
        ws["A3"] = "All Data"

    ws["A3"].alignment = center

    ws.append([
        "Bill No", "Date", "Customer Name", "Category",
        "Total Amount", "Discount","Due", "Final Amount"
    ])

    header_row = ws.max_row
    for cell in ws[header_row]:
        cell.font = bold

    total_sales = 0
    total_discount = 0
    total_due = 0


    for bill in bills:
        ws.append([
            bill.bill_no,
            bill.bill_date.strftime("%d-%m-%Y"),
            bill.customer.name,
            bill.customer.category,
            float(bill.total_amount),
            float(bill.discount),
            float(bill.due_amount),
            float(bill.final_amount)
        ])

        total_sales += float(bill.final_amount)
        total_discount += float(bill.discount)
        total_due += float(bill.due_amount)

    #Total Row
    ws.append([])
    ws.append([
        "", "", "", "TOTAL", "",
        total_discount,
        total_due,
        total_sales
    ])

    total_row = ws.max_row
    for cell in ws[total_row]:
        cell.font = bold

    for col in ws.iter_cols():
        max_length = 0
        col_letter = get_column_letter(col[0].column)

        for cell in col:
            try:
                if cell.value:
                    max_length = max(max_length, len(str(cell.value)))
            except:
                pass

        ws.column_dimensions[col_letter].width = max_length + 2

    reponse = HttpResponse(
        content_type = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    reponse['Content-Disposition'] = 'attachment; filename=report.xlsx'

    wb.save(reponse)
    return reponse


# Download PDF
@login_required
def download_report_pdf(request):

    if not request.user.is_superuser:
        return render(request, '403.html', status=403)

    bills = Bill.objects.select_related('customer')

    category = request.GET.get('category')
    member_type = request.GET.get('member_type')
    date_range = request.GET.get("date_range")

    today = timezone.now().date()

    start = None
    end = None

    if date_range:
        dates = [d.strip() for d in date_range.split(" to ")]

        if len(dates) == 2:

            start = datetime.strptime(dates[0], "%Y-%m-%d").date()

            end = datetime.strptime(dates[1], "%Y-%m-%d").date()

        elif len(dates) == 1 and dates[0]:

            start = datetime.strptime(dates[0], "%Y-%m-%d").date()

            end = start

    if not start and not end:
        start = today - timedelta(days=6)
        end = today

    bills = bills.filter(
        bill_date__range=[start, end]
    )

    if category and category != "all":
        bills = bills.filter(
            customer__category=category
        )

    if member_type == "member":
        bills = bills.filter(
            customer__is_member=True
        )

    elif member_type == "non_member":
        bills = bills.filter(
            customer__is_member=False
        )

    response = HttpResponse(
        content_type='application/pdf'
    )

    response[
        'Content-Disposition'
    ] = 'attachment; filename="report.pdf"'


    doc = SimpleDocTemplate(
        response,
        pagesize=landscape(letter)
    )

    styles = getSampleStyleSheet()

    elements = []

    title = Paragraph(
        "<b>Cinta Print REPORT</b>",
        styles['Title']
    )

    elements.append(title)
    elements.append(Spacer(1, 12))

    if start and end:
        date_text = Paragraph(
            f"From {start.strftime('%d-%m-%Y')} To {end.strftime('%d-%m-%Y')}",
            styles['Normal']
        )

        elements.append(date_text)
        elements.append(Spacer(1, 12))

    data = [[
        "Bill No",
        "Date",
        "Customer",
        "Category",
        "Total",
        "Discount",
        "Due",
        "Final"
    ]]

    total_sales = 0
    total_discount = 0
    total_due = 0

    for bill in bills:

        data.append([
            bill.bill_no,
            bill.bill_date.strftime("%d-%m-%Y"),
            bill.customer.name,
            bill.customer.category,
            f"Rs. {bill.total_amount}",
            f"Rs. {bill.discount}",
            f"Rs. {bill.due_amount}",
            f"Rs. {bill.final_amount}",
        ])

        total_sales += float(bill.final_amount)
        total_discount += float(bill.discount)
        total_due += float(bill.due_amount)

    data.append([
        "",
        "",
        "",
        "TOTAL",
        "",
        f"Rs. {total_discount}",
        f"Rs. {total_due}",
        f"Rs. {total_sales}",
    ])

    table = Table(data)

    table.setStyle(TableStyle([

        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor("#007bff")),

        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),

        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),

        ('GRID', (0, 0), (-1, -1), 1, colors.black),

        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),

        ('BOTTOMPADDING', (0, 0), (-1, 0), 10),

        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),

    ]))

    elements.append(table)

    doc.build(elements)

    return response
    

# Membership Renewal History
@login_required
def membership_history(request):
    transactions = MembershipTransaction.objects.select_related('customer').order_by('-created_at')

    start = request.GET.get('start')
    end = request.GET.get('end')

    if start and end:
        try:
            start_date = datetime.strptime(start, "%Y-%m-%d").date()
            end_date = datetime.strptime(end, "%Y-%m-%d").date()

            transactions = transactions.filter(
                created_at__date__range=(start_date, end_date)
            )
        except:
            pass
    
    total = transactions.aggregate(Sum('amount'))['amount__sum'] or 0

    paginator = Paginator(transactions, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    return render(request, 'membership_history.html', {
        'page_obj': page_obj,
        'total': total,
        'start': start,
        'end': end
    })

@login_required
def update_password(request):
    if not request.user.is_superuser:
        return render(request, '403.html', status=403)
    
    if request.method == "POST":
        current = request.POST.get("current_password")
        new = request.POST.get("new_password")
        confirm = request.POST.get("confirm_password")

        user = request.user

        # 1️⃣ Check current password
        if not user.check_password(current):
            messages.error(request, "Current password is incorrect")
            return redirect('settings')

        # 2️⃣ Check new match
        if new != confirm:
            messages.error(request, "New passwords do not match")
            return redirect('settings')

        # 3️⃣ Optional: validation
        if len(new) < 6:
            messages.error(request, "Password must be at least 6 characters")
            return redirect('settings')

        # 4️⃣ Set new password
        user.set_password(new)
        user.save()

        messages.success(request, "Password updated successfully")
        return redirect('admin_login')  # force re-login

    return redirect('settings')

# From Pricing App
# Auto size show-up
@login_required
def get_sizes(request):
    category_id = request.GET.get("category_id")

    if not category_id or category_id == "None":
        return JsonResponse({
            "sizes": []
        })

    sizes = Size.objects.filter(category_id=category_id)

    data = {
        "sizes": [
            {
                "id": size.id,
                "name": size.name
            }
            for size in sizes
        ]
    }

    return JsonResponse(data)


@login_required
def get_price(request):
    category_id = request.GET.get("category_id")
    size_id = request.GET.get("size_id")
    qty = request.GET.get("qty")
    variant_id = request.GET.get("variant_id")

    # Required fields
    if not (category_id and size_id and qty and variant_id):
        return JsonResponse({
            "price": 0,
            "shop_discount": 0,
            "cs_discount": 0,
            "notes": ""
        })

    try:
        qty = int(qty)
    except (ValueError, TypeError):
        return JsonResponse({
            "price": 0,
            "shop_discount": 0,
            "cs_discount": 0,
            "notes": ""
        })

    # Match exact category + size + variant + qty slab
    category = Category.objects.filter(pk=category_id).first()
    size = Size.objects.filter(pk=size_id, category=category).first() if category else None
    variant = Variant.objects.filter(pk=variant_id, size=size).first() if size else None
    price_rule = get_code_price_rule(category.name, size.name, variant.name, qty) if category and size and variant else None

    # if not price_rule:
    #     return JsonResponse({
    #         "price": 0,
    #         "shop_discount": 0,
    #         "cs_discount": 0,
    #         "notes": ""
    #     })

    # Bill Book: flat member discount (the page applies it to members only)
    bill_book = bool(category) and is_bill_book(category.name)

    if not price_rule:

        latest_discount_rule = get_latest_price_rule(category.name, size.name, variant.name) if category and size and variant else None

        return JsonResponse({
            "price": 0,
            "shop_discount": float(
                latest_discount_rule.shop_discount or 0
            ) if latest_discount_rule else 0,

            "cs_discount": BILL_BOOK_MEMBER_DISCOUNT if bill_book else (float(
                latest_discount_rule.cs_discount or 0
            ) if latest_discount_rule else 0),

            "notes": ""
        })

    # Main price
    

    return JsonResponse({
        "price": float(price_rule.price or 0),
        "shop_discount": float(price_rule.shop_discount or 0),
        "cs_discount": BILL_BOOK_MEMBER_DISCOUNT if bill_book else float(price_rule.cs_discount or 0),
        "notes": price_rule.notes or ""
    })

@login_required
def get_discount(request):
    category_id = request.GET.get("category_id")
    customer_type = request.GET.get("customer_type")

    if not (category_id and customer_type):
        return JsonResponse({"discount":0})
    
    discount = CategoryDiscount.objects.filter(
        category_id=category_id,
        member_type__name__iexact=customer_type
    ).first()

    if discount:
        return JsonResponse({
            "discount": discount.discount_percent
        })
    
    return JsonResponse({
        "discount": 0
    })

@login_required
def get_variants(request):
    size_id = request.GET.get("size_id")
    size = Size.objects.select_related("category").filter(pk=size_id).first() if size_id else None

    if not size:
        return JsonResponse({"variants": []})

    # Bill Book exposes only the two duplicate-print options for every size.
    # Create missing size-specific rows (e.g. A6) so the existing billing
    # form can load them. Other categories retain their original behavior.
    if "bill book" in (size.category.name or "").casefold():
        allowed = [("Dupl. Print", False), ("Dupl. Low Print", True)]
        result = []
        for order, (label, low_print) in enumerate(allowed):
            variant = Variant.objects.filter(size=size, name__iexact=label).first()
            if not variant:
                candidates = Variant.objects.filter(
                    size=size, name__icontains="dupl"
                ).order_by("display_order", "name")
                variant = next(
                    (item for item in candidates
                     if ("low" in item.name.casefold()) == low_print),
                    None,
                )
            if not variant:
                variant = Variant.objects.create(
                    size=size, name=label, display_order=order
                )
            result.append({"id": variant.id, "name": label})
        return JsonResponse({"variants": result})

    variants = Variant.objects.filter(size=size)
    # Sticker sizes (A4/A3 Sticker) offer only the "Sticker" variant.
    if "sticker" in size.name.casefold():
        stickers = variants.filter(name__iexact="Sticker")
        if stickers.exists():
            variants = stickers
    variants = variants.order_by("display_order", "name")

    return JsonResponse({
        "variants": [{"id": item.id, "name": item.name} for item in variants]
    })


# Orders
@login_required
def orders_page(request):
    query = request.GET.get("q", "")
    status_filter = request.GET.get("status", "")

    orders_list = Order.objects.select_related("customer").order_by("-id")

    # SEARCH
    if query:
        orders_list = orders_list.filter(
            Q(customer__name__icontains=query) |
            Q(customer__phone__icontains=query) |
            Q(work_name__icontains=query)
        )

    # STATUS FILTER
    if status_filter:
        orders_list = orders_list.filter(status=status_filter)

    # PAGINATION
    paginator = Paginator(orders_list, 7)  
    page_number = request.GET.get("page")
    orders = paginator.get_page(page_number)

    today = timezone.now().date()

    query_params = request.GET.copy()

    if 'page' in query_params:
        query_params.pop('page')

    query_string = query_params.urlencode()

    # SUMMARY COUNTS
    pending_count = Order.objects.filter(status="pending").count()
    progress_count = Order.objects.filter(status="progress").count()
    completed_count = Order.objects.filter(status="completed").count()

    overdue_count = Order.objects.filter(
        delivery_date__lt=today
    ).exclude(status__in=["delivered", "cancelled"]).count()

    return render(request, "orders.html", {
        "orders": orders,
        "today": today,
        "pending_count": pending_count,
        "progress_count": progress_count,
        "completed_count": completed_count,
        "overdue_count": overdue_count,
        "query_string": query_string,
    })

@login_required
def quotations(request):

    query = request.GET.get("q", "")

    quotations = Quotation.objects.all().order_by("-id")

    if query:
        quotations = quotations.filter(
            Q(customer_name__icontains=query) |
            Q(customer_phone__icontains=query) |
            Q(work_name__icontains=query)
        )

    paginator = Paginator(quotations, 7)

    page_number = request.GET.get("page")

    page_obj = paginator.get_page(page_number)

    query_params = request.GET.copy()

    if "page" in query_params:
        query_params.pop("page")

    query_string = query_params.urlencode()

    return render(request, "quotations.html", {
        "quotations": page_obj,
        "query_string": query_string,
    })

@login_required
def cancel_order(request, id):

    order = get_object_or_404(Order, id=id)

    order.status = "cancelled"

    order.save()

    messages.success(request, "Order cancelled successfully")

    page = request.GET.get("page", 1)

    return redirect(f"/orders/?page={page}")

@login_required
def add_quotation(request):

    customers = Customer.objects.all().order_by("name")
    categories = Category.objects.all().order_by("name")
    digital_categories = DigitalCategory.objects.all()

    if request.method == "POST":
        last = Quotation.objects.order_by("-id").first()

        next_no = 1

        if last:
            next_no = last.id + 1
        
        quotation = Quotation.objects.create(
            quotation_no=f"Q{next_no:04d}",
            customer_name=request.POST.get("customer_name"),
            customer_phone=request.POST.get("customer_phone"),
            work_name=request.POST.get("work_name"),
            quotation_date=datetime.strptime(
                request.POST.get("quotation_date"),
                "%d-%m-%Y"
            ).date(),

            valid_until=datetime.strptime(
                request.POST.get("valid_until"),
                "%d-%m-%Y"
            ).date()
            if request.POST.get("valid_until")
            else None,

            # notes=request.POST.get("notes"),

            total_amount=Decimal(
                request.POST.get("total_amount") or 0
            )
        )

        items_json = request.POST.get("items_json", "[]")

        print("RAW ITEMS =", items_json)

        items = json.loads(items_json)

        print("ITEM COUNT =", len(items))

        for item in items:

            is_digital = item.get("billing_type") == "digital"
            is_manual = item.get("category_id") == "manual"

            if is_manual:

                QuotationItem.objects.create(
                    quotation=quotation,

                    billing_type="normal",
                    manual_name=item.get("variant"),  # front-end stores the typed name in "variant"

                    category_id=None,
                    size_id=None,
                    variant_id=None,

                    customer_type=item.get("customer_type"),
                    work_type=item.get("delivery_type"),

                    qty=item.get("qty"),
                    job=item.get("job"),
                    price=item.get("price"),
                    total=item.get("total"),
                )
                continue

            QuotationItem.objects.create(
                quotation=quotation,

                billing_type=item.get("billing_type"),

                # Normal Print
                category_id=None if is_digital else item.get("category_id"),
                size_id=None if is_digital else item.get("size_id"),
                variant_id=None if is_digital else item.get("variant_id"),

                # Digital Print
                digital_category_id=item.get("category_id") if is_digital else None,
                digital_gsm_id=item.get("size_id") if is_digital else None,
                digital_product_id=item.get("variant_id") if is_digital else None,

                digital_lamination_id=item.get("lamination_id") or None,

                customer_type=item.get("customer_type"),

                work_type=item.get("delivery_type"),

                side=item.get("side"),
                side_name=item.get("side_name"),

                qty=item.get("qty"),
                job=item.get("job"),
                price=item.get("price"),
                total=item.get("total"),
            )

        messages.success(request, "Quotation saved successfully")

        return redirect("quotations")

    return render(request, "add_quotation.html", {
        "customers": customers,
        "categories": categories,
        "digital_categories": digital_categories,
        "delivery_types": DeliveryType.objects.all(),
        }
    )

@login_required
def edit_quotation(request, id):

    quotation = get_object_or_404(
        Quotation,
        id=id
    )

    if request.method == "POST":

        quotation.customer_name = request.POST.get("customer_name")
        quotation.customer_phone = request.POST.get("customer_phone")
        quotation.work_name = request.POST.get("work_name")
        quotation.notes = request.POST.get("notes")
        quotation.total_amount = request.POST.get("total_amount")

        quotation.save()

        # Get items from hidden field
        items_json = request.POST.get("items_json", "[]")
        items = json.loads(items_json)

        # Delete old items
        quotation.items.all().delete()

        # Create new items
        for item in items:

            if item.get("category_id") == "manual":

                QuotationItem.objects.create(
                    quotation=quotation,
                    billing_type="normal",
                    manual_name=item.get("variant"),

                    category_id=None,
                    size_id=None,
                    variant_id=None,

                    customer_type=item.get("customer_type"),
                    work_type=item.get("delivery_type"),

                    qty=item.get("qty"),
                    job=item.get("job", 1),
                    price=item.get("price"),
                    total=item.get("total"),
                )
                continue

            if item.get("billing_type") == "digital":

                QuotationItem.objects.create(
                    quotation=quotation,
                    billing_type="digital",

                    digital_category_id=item.get("category_id") or None,
                    digital_gsm_id=item.get("size_id") or None,
                    digital_product_id=item.get("variant_id") or None,

                    digital_lamination_id=item.get("lamination_id") or None,
                    customer_type=item.get("customer_type"),

                    work_type=item.get("delivery_type"),

                    side=item.get("side"),
                    side_name=item.get("side_name"),

                    qty=item.get("qty"),
                    job=item.get("job", 1),
                    price=item.get("price"),
                    total=item.get("total"),
                )

            else:

                QuotationItem.objects.create(
                    quotation=quotation,
                    billing_type="normal",

                    category_id=item.get("category_id") or None,
                    size_id=item.get("size_id") or None,
                    variant_id=item.get("variant_id") or None,

                    qty=item.get("qty"),
                    job=item.get("job", 1),
                    price=item.get("price"),
                    total=item.get("total"),
                )
        query_string = request.GET.urlencode()

        if query_string:
            return redirect(f"/quotations/?{query_string}")

        return redirect("/quotations/")

    return render(
        request,
        "edit_quotation.html",
        {
            "quotation": quotation,
            "categories": Category.objects.all(),
            "digital_categories": DigitalCategory.objects.all(),
            "delivery_types": DeliveryType.objects.all(),
        }
    )

@login_required
def delete_quotation(request, id):

    quotation = get_object_or_404(
        Quotation,
        id=id
    )

    if request.method == "POST":
        quotation.delete()

    query_string = request.META.get("QUERY_STRING", "")

    if query_string:
        return redirect(f"/quotations/?{query_string}")

    return redirect("/quotations/")
    

@login_required
def quotation_bill(request, id):

    quotation = get_object_or_404(
        Quotation,
        id=id
    )

    items = quotation.items.all()

    return render(request, 'quotation_bill.html', {
        'quotation': quotation,
        'items': items,
        "return_page": request.GET.get("page", 1)
    })

@login_required
def live_search_quotations(request):

    query = request.GET.get("q", "")

    quotations = (
        Quotation.objects
        .filter(
            Q(customer_name__icontains=query) |
            Q(customer_phone__startswith=query)
        )
        .values("customer_name", "customer_phone")
        .distinct()[:5]
    )

    data = [
        {
            "name": q["customer_name"],
            "phone": q["customer_phone"]
        }
        for q in quotations
    ]

    return JsonResponse({"customers": data})

@login_required
def order_history(request):
    query = request.GET.get("q", "")

    bills = Bill.objects.filter(
        order__isnull=False
    ).select_related(
        "customer", "order"
    ).order_by("-id")

    if query:
        bills = bills.filter(
            Q(customer__name__icontains=query) |
            Q(order__work_name__icontains=query)
        )
    
    paginator = Paginator(bills, 9)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    return render (request, 'order_history.html', {
        "page_obj": page_obj,
        "query_string": request.GET.urlencode(),
    })


# Update Order
@login_required
def update_order_status(request, id, new_status):
    order = get_object_or_404(Order, id=id)

    valid_flow = {
        "pending": "progress",
        "progress": "completed",
        "completed": "delivered",
    }

    current_status = order.status


    if current_status in valid_flow and valid_flow[current_status] == new_status:
        order.status = new_status
        order.save()

    page = request.GET.get("page", 1)
    status = request.GET.get("status", "")
    q = request.GET.get("q", "")
    url = f"/orders/?page={page}"

    if status:
        url += f"&status={status}"
    
    if q:
        url += f"&q={q}"
    return redirect(url)

# Edit Order
@login_required
def edit_order(request, id):
    order = get_object_or_404(Order, id=id)
    digital_categories = DigitalCategory.objects.all()

    if request.method == "POST":
        order.work_name = request.POST.get("work_name")
        order.notes = request.POST.get("notes")

        order_date = request.POST.get("order_date")
        delivery_date = request.POST.get("delivery_date")

        if order_date:
            order.order_date = datetime.strptime(
                order_date,
                "%d-%m-%Y"
            ).date()
            
        if delivery_date:
            order.delivery_date = datetime.strptime(
                delivery_date,
                "%d-%m-%Y"
            ).date()
        else:
            order.delivery_date = None

        order.total_amount = Decimal(request.POST.get("total_amount") or 0)
        order.advance_paid = Decimal(request.POST.get("advance_paid") or 0)

        order.due_amount = (
            order.total_amount - order.advance_paid
        )

        if order.due_amount < 0:
            order.due_amount = 0

        order.status = request.POST.get("status")

        customer_id = request.POST.get("customer_id")
        if customer_id:
            order.customer = get_object_or_404(Customer, id=customer_id)
        
        # DELETE OLD ITEMS
        order.items.all().delete()

        # GET NEW ITEMS
        categories = request.POST.getlist("item_category[]")
        sizes = request.POST.getlist("item_size[]")
        variants = request.POST.getlist("item_variant[]")
        laminations = request.POST.getlist("item_lamination[]")
        delivery_types = request.POST.getlist("item_delivery_type[]")
        qtys = request.POST.getlist("item_qty[]")
        prices = request.POST.getlist("item_price[]")
        totals = request.POST.getlist("item_total[]")

        # SAVE AGAIN
        billing_types = request.POST.getlist("billing_type[]")
        customer_types = request.POST.getlist("customer_type[]")
        work_types = request.POST.getlist("work_type[]")
        sides = request.POST.getlist("item_side[]")
        side_names = request.POST.getlist("item_side_name[]")

        for i in range(len(categories)):

            billing_type = billing_types[i]

            if billing_type == "digital":

                OrderItem.objects.create(

                    order=order,

                    billing_type="digital",

                    digital_category_id=categories[i] if categories[i] else None,

                    digital_gsm_id=sizes[i] if sizes[i] else None,

                    digital_product_id=variants[i] if variants[i] else None,

                    digital_lamination_id=laminations[i] if i < len(laminations) else None,

                    customer_type=customer_types[i] if i < len(customer_types) else "",

                    work_type=work_types[i] if i < len(work_types) else "",
                    
                    side=sides[i] if i < len(sides) else "",

                    delivery_type_id=(
                        delivery_types[i]
                        if i < len(delivery_types)
                        else None
                    ),

                    side_name=side_names[i] if i < len(side_names) else "",

                    qty=qtys[i],

                    price=prices[i],

                    total=totals[i]
                )

            else:

                OrderItem.objects.create(

                    order=order,

                    billing_type="normal",

                    category_id=categories[i] if categories[i] else None,

                    size_id=sizes[i] if sizes[i] else None,

                    variant_id=variants[i] if variants[i] else None,

                    qty=qtys[i],

                    price=prices[i],

                    total=totals[i]
                )

        order.save()

        messages.success(request, "Order updated successfully")
        page = request.GET.get("page", 1)
        return redirect(f'/orders/?page={page}')

    customers = Customer.objects.all().order_by('name')

    categories = Category.objects.all().order_by("name")

    return render(request, 'edit_order.html', {
        'order': order,
        'customers': customers,
        'categories': categories,
        'digital_categories': digital_categories,
        "delivery_types": DeliveryType.objects.all(),
    })

from .models import (Customer, Category, Order, OrderItem)
@login_required
def add_order(request):
    customers = Customer.objects.all().order_by("name")
    categories = Category.objects.all().order_by("name")
    digital_categories = DigitalCategory.objects.all()

    if request.method == "POST":
        
        try:
            customer_id = request.POST.get("customer")
            if not customer_id:
                messages.error(request, "Please select a customer")
                return render(request, "add_order.html", {
                    "customers": customers,
                    "categories": categories,
                })
            
            customer = get_object_or_404(Customer, id=customer_id)

            work_name = request.POST.get("work_name")

            notes = request.POST.get("notes")

            order_date = request.POST.get("order_date")
            delivery_date = request.POST.get("delivery_date")

            if not delivery_date:
                messages.error(request, "Please select delivery date")
                return render(request, "add_order.html", {
                    "customers": customers,
                    "categories": categories,
                    "digital_categories": digital_categories,
                    "today": date.today(),
                })

            if order_date:
                order_date = datetime.strptime(
                    order_date,
                    "%d-%m-%Y"
                ).date()
            
            if delivery_date:
                delivery_date = datetime.strptime(
                    delivery_date,
                    "%d-%m-%Y"
                ).date()
            else:
                delivery_date = None

            total_amount = Decimal(request.POST.get("total_amount") or 0)
            advance_paid = Decimal(request.POST.get("advance_paid") or 0)

            if advance_paid < 0:
                advance_paid = Decimal(0)
            
            if advance_paid > total_amount:
                advance_paid = total_amount
            
            due_amount = total_amount - advance_paid

            order = Order.objects.create(
                customer=customer,
                notes=notes,
                work_name=work_name,
                order_date=order_date,
                delivery_date=delivery_date,
                total_amount=total_amount,
                advance_paid=advance_paid,
                due_amount=due_amount,
                status=request.POST.get("status")
            )

            # ITEMS
            categories_ids = request.POST.getlist("item_category[]")
            sizes = request.POST.getlist("item_size[]")
            variants = request.POST.getlist("item_variant[]")
            laminations = request.POST.getlist("item_lamination[]")
            delivery_types = request.POST.getlist("item_delivery_type[]")

            sides = request.POST.getlist("item_side[]")
            side_names = request.POST.getlist("item_side_name[]")

            qtys = request.POST.getlist("item_qty[]")
            jobs = request.POST.getlist("item_job[]")
            prices = request.POST.getlist("item_price[]")
            totals = request.POST.getlist("item_total[]")

            item_count = min(
                len(categories_ids),
                len(sizes),
                len(variants),
                len(qtys),
                len(prices),
                len(totals),
            )

            if item_count == 0:
                messages.error(request, "Add at least one item")

                return render(request, "add_order.html", {
                    "customers": customers,
                    "categories": categories,
                    "today": date.today(),
                })

            billing_types = request.POST.getlist("billing_type[]")
            customer_types = request.POST.getlist("customer_type[]")

            work_types = request.POST.getlist("work_type[]")

            for i in range(item_count):

                if not categories_ids[i]:
                    continue

                # DIGITAL PRINT
                if billing_types[i] == "digital":

                    OrderItem.objects.create(

                        order=order,

                        billing_type="digital",

                        digital_category_id=categories_ids[i],

                        digital_gsm_id=sizes[i] if sizes[i] else None,

                        digital_product_id=variants[i] if variants[i] else None,

                        digital_lamination_id=laminations[i] if i < len(laminations) else None,

                        customer_type=customer_types[i] if i < len(customer_types) else "",

                        work_type=work_types[i] if i < len(work_types) else "",

                        side=sides[i] if i < len(sides) else "",

                        side_name=side_names[i] if i < len(side_names) else "",

                        qty=Decimal(str(qtys[i] or 0)),

                        job=jobs[i] if i < len(jobs) else 1,

                        price=Decimal(str(prices[i] or 0)),

                        total=Decimal(str(totals[i] or 0)),

                        delivery_type_id=(
                                delivery_types[i]
                                if i < len(delivery_types)
                                else None
                            ),
                    )

                # NORMAL PRINT
                else:

                    OrderItem.objects.create(

                        order=order,

                        billing_type="normal",

                        category_id=categories_ids[i],

                        size_id=sizes[i] if sizes[i] else None,

                        variant_id=variants[i] if variants[i] else None,

                        qty=Decimal(str(qtys[i] or 0)),

                        job=jobs[i] if i < len(jobs) else 1,

                        price=Decimal(str(prices[i] or 0)),

                        total=Decimal(str(totals[i] or 0))
                    )

            messages.success(request, "Order added successfully")
            return redirect("orders_page")
        
        except Exception as e:
            print("ADD ORDER ERROR")
            print(traceback.format_exc())

            messages.error(request, str(e))

    context = {
        "customers": customers,
        "today": date.today(),
        "digital_categories": digital_categories,
        "categories":categories,
        "delivery_types": DeliveryType.objects.all(),
    }

    return render(request, "add_order.html", context)


# Delete Order
@login_required
@require_POST
def delete_order(request, id):
    if not request.user.is_superuser:
        return render(request, '403.html', status=403)
    
    order = get_object_or_404(Order, id=id)
    order.delete()

    messages.success(request, "Order deleted successfully")
    page = request.GET.get("page", 1)
    return redirect(f'/orders/?page={page}')

#Due
@login_required
def pay_due(request):

    if request.method == "POST":

        data = json.loads(request.body)

        customer_id = data.get("customer_id")

        amount = Decimal(data.get("amount"))

        customer = Customer.objects.get(id=customer_id)

        if amount > customer.due_amount:
            return JsonResponse({
                "success": False,
                "error": "Amount exceeds due"
            })

        customer.due_amount -= amount

        customer.save()

        return JsonResponse({
            "success": True
        })

    return JsonResponse({
        "success": False
    })

@login_required
def generate_bill_from_order(request, order_id):

    order = Order.objects.get(id=order_id)

    return redirect(
    f"/billing/?customer={order.customer.id}&order={order.id}"
)

@login_required
def get_order_price(request):

    category_id = request.GET.get("category_id")
    size_id = request.GET.get("size_id")
    variant_id = request.GET.get("variant_id")
    qty = int(request.GET.get("qty", 1))

    category = Category.objects.filter(pk=category_id).first()
    size = Size.objects.filter(pk=size_id, category=category).first() if category else None
    variant = Variant.objects.filter(pk=variant_id, size=size).first() if size else None
    rule = get_code_price_rule(category.name, size.name, variant.name, qty) if category and size and variant else None

    if rule:
        return JsonResponse({
            "price": str(rule.price)
        })

    return JsonResponse({
        "price": 0
    })


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# WhatsApp Cloud API webhook  (Meta -> POST /webhook/)
#
# GET  = Meta's one-time "verify" handshake (needs WHATSAPP_VERIFY_TOKEN in the environment).
# POST = every customer message and every delivery status (sent / delivered / read / failed).
#
# Customer messages go to the Shop Portal inbox (ShopWhatsappMessage) when a shop with the Messages
# module owns the conversation, otherwise to the Cinta Print admin inbox (WhatsappMessage).
# Meta may send several messages / statuses in ONE request, so everything is looped, and one bad
# message never stops the rest. The view always answers 200 once the body is parsed so Meta does not
# keep re-sending; messages are saved with get_or_create so a re-send can never duplicate a row.
# ---------------------------------------------------------------------------
from .wa_content import describe_message

_WA_STATUS_RANK = {"sent": 1, "delivered": 2, "read": 3}
_WA_MEDIA_TYPES = ("image", "document", "video", "audio", "sticker")


def _wa_digits(value):
    return "".join(ch for ch in str(value or "") if ch.isdigit())


def _wa_message_content(msg):
    """(body_text, media_id, media_filename) for one incoming WhatsApp message object."""
    msg_type = msg.get("type", "text")
    if msg_type in _WA_MEDIA_TYPES:
        media = msg.get(msg_type) or {}
        return media.get("caption", ""), media.get("id"), media.get("filename", "")
    if msg_type == "button":
        return (msg.get("button") or {}).get("text", ""), None, ""
    if msg_type == "interactive":
        inter = msg.get("interactive") or {}
        reply = inter.get("button_reply") or inter.get("list_reply") or {}
        return reply.get("title") or describe_message(msg), None, ""
    if msg_type == "location":
        loc = msg.get("location") or {}
        label = loc.get("name") or loc.get("address") or ""
        maps = f"https://maps.google.com/?q={loc.get('latitude')},{loc.get('longitude')}"
        return (f"{label}\n{maps}" if label else maps), None, ""
    if msg_type == "reaction":
        return (msg.get("reaction") or {}).get("emoji") or describe_message(msg), None, ""
    if msg_type == "text":
        return (msg.get("text") or {}).get("body", ""), None, ""
    return describe_message(msg), None, ""  # contacts, order, unsupported ...


def _wa_shop_for(customer_phone, webhook_phone_id):
    """The Shop Portal account that owns this conversation, or None (-> admin inbox).

    One shop with Messages enabled owns every conversation. With several, a customer stays with the shop
    they already talk to, else the shop that has them in its customer list."""
    from .models import ShopWorkspaceRecord
    from .utils import PHONE_NUMBER_ID as CONFIGURED_ID

    # a message sent to some other WhatsApp number is not ours to route
    if webhook_phone_id and CONFIGURED_ID and str(webhook_phone_id) != str(CONFIGURED_ID):
        return None
    shops = list(Shop.objects.filter(module_messages=True, portal_access=True, user__is_active=True).order_by("id"))
    if len(shops) <= 1:
        return shops[0] if shops else None
    tail = _wa_digits(customer_phone)[-10:]
    prev = ShopWhatsappMessage.objects.filter(shop__in=shops, phone__endswith=tail).order_by("-id").first()
    if prev:
        return prev.shop
    for shop in shops:
        for row in ShopWorkspaceRecord.objects.filter(shop=shop, record_type="customer").only("data"):
            if _wa_digits((row.data or {}).get("phone"))[-10:] == tail:
                return shop
    return None


def _wa_shop_customer_name(shop, customer_phone, profile_name):
    from .models import ShopWorkspaceRecord
    tail = _wa_digits(customer_phone)[-10:]
    for row in ShopWorkspaceRecord.objects.filter(shop=shop, record_type="customer").only("data"):
        data = row.data or {}
        if _wa_digits(data.get("phone"))[-10:] == tail and data.get("name"):
            return str(data["name"])[:150]
    return (profile_name or "")[:150]


def _wa_save_media(obj, media_bytes, media_filename, media_mime_type, wa_message_id):
    if not media_bytes or obj.media:
        return
    ext = (media_filename.rsplit(".", 1)[-1] if "." in media_filename
           else (mimetypes.guess_extension(media_mime_type or "") or "").lstrip("."))
    obj.media.save(media_filename or f"{wa_message_id}.{ext or 'bin'}", ContentFile(media_bytes), save=True)


def _wa_handle_status(status):
    msg_id, new = status.get("id"), status.get("status")
    if not msg_id or not new:
        return
    row = ShopWhatsappMessage.objects.filter(wa_message_id=msg_id).first()
    if row:
        # a late "sent" must not overwrite "read"; "failed" always wins
        if new == "failed" or _WA_STATUS_RANK.get(new, 0) > _WA_STATUS_RANK.get(row.status, 0):
            row.status = new
            row.save(update_fields=["status"])
    if new == "failed":
        for err in status.get("errors", []):
            logger.warning("[WA FAILED] to=%s code=%s title=%s details=%s", status.get("recipient_id"),
                           err.get("code"), err.get("title"), (err.get("error_data") or {}).get("details"))


def _wa_handle_message(msg, value):
    customer_phone = msg.get("from")
    wa_message_id = msg.get("id")
    if not (customer_phone and wa_message_id):
        return
    msg_type = msg.get("type", "text")
    body_text, media_id, media_filename = _wa_message_content(msg)

    media_bytes, media_mime_type = None, ""
    if media_id:
        media_bytes, media_mime_type = download_whatsapp_media(media_id)
        if not media_bytes:
            logger.warning("Could not download WhatsApp media %s; saving the message without the file", media_id)

    profile_name = ""
    for contact in value.get("contacts") or []:
        if _wa_digits(contact.get("wa_id")) == _wa_digits(customer_phone):
            profile_name = (contact.get("profile") or {}).get("name", "")

    shop = _wa_shop_for(customer_phone, str((value.get("metadata") or {}).get("phone_number_id") or ""))
    if shop:
        row, _ = ShopWhatsappMessage.objects.get_or_create(
            wa_message_id=wa_message_id,
            defaults={
                "shop": shop, "direction": "in", "phone": customer_phone,
                "customer_name": _wa_shop_customer_name(shop, customer_phone, profile_name),
                "message_type": msg_type, "body": body_text, "media_mime_type": media_mime_type or "",
                "media_filename": media_filename, "raw_payload": msg, "status": "received",
            },
        )
        _wa_save_media(row, media_bytes, media_filename, media_mime_type, wa_message_id)
        return

    # ---- Cinta Print admin inbox (no shop owns this conversation)
    matching_customer = Customer.objects.filter(phone__endswith=customer_phone[-10:]).first()
    wa_msg, created = WhatsappMessage.objects.get_or_create(
        wa_message_id=wa_message_id,
        defaults={
            "direction": "in", "phone": customer_phone, "customer": matching_customer,
            "message_type": msg_type, "body": body_text, "media_mime_type": media_mime_type or "",
            "media_filename": media_filename, "raw_payload": msg,
        },
    )
    if not created:
        changed = []
        if not wa_msg.media_mime_type and media_mime_type:
            wa_msg.media_mime_type = media_mime_type
            changed.append("media_mime_type")
        if not wa_msg.media_filename and media_filename:
            wa_msg.media_filename = media_filename
            changed.append("media_filename")
        if changed:
            wa_msg.save(update_fields=changed)
    _wa_save_media(wa_msg, media_bytes, media_filename, media_mime_type, wa_message_id)


@csrf_exempt
def whatsapp_webhook(request):
    if request.method == "GET":
        verify_token = os.getenv("WHATSAPP_VERIFY_TOKEN")
        mode = request.GET.get("hub.mode")
        token = request.GET.get("hub.verify_token")
        challenge = request.GET.get("hub.challenge", "")
        if verify_token and mode == "subscribe" and token == verify_token:
            return HttpResponse(challenge)
        return HttpResponse("Verification failed", status=403)

    if request.method != "POST":
        return HttpResponse(status=405)

    try:
        data = json.loads(request.body or b"{}")
    except ValueError:
        return JsonResponse({"error": "Invalid JSON"}, status=400)

    for entry in data.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            for status in value.get("statuses") or []:
                try:
                    _wa_handle_status(status)
                except Exception:  # noqa: BLE001
                    logger.exception("WhatsApp status update failed")
            for msg in value.get("messages") or []:
                try:
                    _wa_handle_message(msg, value)
                except Exception:  # noqa: BLE001
                    logger.exception("WhatsApp incoming message failed: %s", msg.get("id"))
    return JsonResponse({"status": "received"})


def whatsapp_messages_page(request):
    """Admin inbox: one row per customer conversation (like a normal chat app),
    not one row per raw message. Click 'View Chat' to open the full thread."""

    search_query = request.GET.get("q", "").strip()

    phones = WhatsappMessage.objects.values("phone").annotate(last_time=Max("created_at")).order_by("-last_time")

    conversations = []
    for row in phones:
        phone = row["phone"]

        last_msg = WhatsappMessage.objects.filter(phone=phone).order_by("-created_at").first()
        if not last_msg:
            continue

        customer_name = last_msg.customer.name if last_msg.customer else None

        if search_query:
            haystack = f"{phone} {customer_name or ''} {last_msg.body}".lower()
            if search_query.lower() not in haystack:
                continue

        unread = WhatsappMessage.objects.filter(phone=phone, direction="in", is_read=False).count()

        conversations.append({
            "phone": phone,
            "customer_name": customer_name,
            "last_message": last_msg,
            "unread": unread,
        })

    paginator = Paginator(conversations, 25)
    page_obj = paginator.get_page(request.GET.get("page"))

    unread_count = (
        WhatsappMessage.objects.filter(direction="in", is_read=False)
        .values("phone")
        .distinct()
        .count()
    )

    return render(request, "whatsapp_messages.html", {
        "page_obj": page_obj,
        "unread_count": unread_count,
    })


@login_required
def whatsapp_chat_view(request, phone):
    """Full two-way WhatsApp conversation."""

    phone = str(phone).strip()

    # Find customer safely
    customer = Customer.objects.filter(
        phone__endswith=phone[-10:]
    ).first()

    if request.method == "POST":
        text = request.POST.get("message", "").strip()

        if text:
            result = send_whatsapp_text(phone, text)

            if result.get("messages"):
                wa_id = result["messages"][0].get("id")

                WhatsappMessage.objects.create(
                    direction="out",
                    phone=phone,
                    customer=customer,
                    message_type="text",
                    body=text,
                    wa_message_id=wa_id,
                    is_read=True,
                )
            else:
                error_msg = result.get("error", {}).get(
                    "message",
                    "Unknown error"
                )
                messages.error(
                    request,
                    f"Failed to send: {error_msg}"
                )

        return redirect("whatsapp_chat", phone=phone)

    thread = WhatsappMessage.objects.filter(
        phone=phone
    ).order_by("created_at")

    # ---------------------------------------------------------
    # Repair WhatsApp media that was saved without the file.
    #
    # Older messages may have the WhatsApp media ID inside
    # raw_payload even though the actual file was not downloaded.
    # ---------------------------------------------------------
    for wa_msg in thread:

        if wa_msg.message_type not in (
            "image",
            "document",
            "video",
            "audio",
            "sticker",
        ):
            continue

        # File already exists
        if wa_msg.media:
            continue

        try:
            payload = wa_msg.raw_payload or {}

            media_data = payload.get(
                wa_msg.message_type,
                {}
            )

            media_id = media_data.get("id")

            if not media_id:
                continue

            print(
                f"[MEDIA RETRY] {wa_msg.message_type} "
                f"message={wa_msg.id} media_id={media_id}"
            )

            media_bytes, media_mime_type = download_whatsapp_media(
                media_id
            )

            if not media_bytes:
                print(
                    f"[MEDIA RETRY FAILED] "
                    f"message={wa_msg.id}"
                )
                continue

            # Update MIME type if missing
            if not wa_msg.media_mime_type and media_mime_type:
                wa_msg.media_mime_type = media_mime_type

            # Find a suitable extension
            if wa_msg.media_filename and "." in wa_msg.media_filename:
                filename = wa_msg.media_filename
            else:
                extension = (
                    mimetypes.guess_extension(
                        media_mime_type or ""
                    ) or ""
                ).lstrip(".")

                filename = (
                    f"{media_id}.{extension or 'bin'}"
                )

            wa_msg.media.save(
                filename,
                ContentFile(media_bytes),
                save=False,
            )

            wa_msg.save(
                update_fields=[
                    "media",
                    "media_mime_type",
                ]
            )

            print(
                f"[MEDIA RETRY SUCCESS] "
                f"{wa_msg.media.name}"
            )

        except Exception as e:
            print(
                f"[MEDIA RETRY ERROR] "
                f"message={wa_msg.id}: {e}"
            )

    # Opening the chat = reading it
    thread.filter(
        direction="in",
        is_read=False
    ).update(is_read=True)

    customer = Customer.objects.filter(
        phone__endswith=phone[-10:]
    ).first()

    return render(request, "whatsapp_chat.html", {
        "phone": phone,
        "customer": customer,
        "thread": thread,
    })


@require_POST
def mark_whatsapp_message_read(request, id):
    msg = get_object_or_404(WhatsappMessage, id=id)
    msg.is_read = True
    msg.save(update_fields=["is_read"])
    return redirect(request.META.get("HTTP_REFERER", "whatsapp_messages"))


# def send_order_whatsapp(request, order_id):
#     order = get_object_or_404(Order, id=order_id)

#     result = send_order_complete_message(order)

#     if result.get("messages"):
#         messages.success(request, f"WhatsApp message sent to {order.customer.name}")
#     else:
#         error_msg = result.get("error", {}).get("message", "Unknown error")
#         messages.error(request, f"Failed to send WhatsApp: {error_msg}")

#     return redirect(request.META.get('HTTP_REFERER', 'orders_page'))

def send_order_whatsapp(request, order_id):
    order = get_object_or_404(Order, id=order_id)

    result = send_order_complete_message(order)

    if result.get("messages"):
        wa_message_id = result["messages"][0].get("id")

        phone = format_phone(order.customer.phone)

        WhatsappMessage.objects.create(
            direction="out",
            phone=phone,
            customer=order.customer,
            message_type="template",
            body=f"Order completed notification sent for: {order.work_name}",
            wa_message_id=wa_message_id,
            is_read=True,
            raw_payload=result,
        )

        messages.success(
            request,
            f"WhatsApp message sent to {order.customer.name}"
        )
    else:
        error_msg = result.get("error", {}).get(
            "message",
            "Unknown error"
        )

        messages.error(
            request,
            f"Failed to send WhatsApp: {error_msg}"
        )

    return redirect(
        request.META.get("HTTP_REFERER", "orders_page")
    )