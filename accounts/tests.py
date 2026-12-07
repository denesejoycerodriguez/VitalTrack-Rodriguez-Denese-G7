import io

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from PIL import Image

from .models import CustomUser

PW = "Str0ng-Pass-9271"

def make_user(username="nina", role=CustomUser.Role.NURSE, email=None, **kw):
    return CustomUser.objects.create_user(
        username=username, email=email or f"{username}@school.test", password=PW, role=role, **kw
    )


class RegistrationTests(TestCase):
    data = {
        "first_name": "Ana", "last_name": "Cruz", "username": "ana", "email": "ana@school.test",
        "contact_number": "09171234567", "password1": PW, "password2": PW,
    }

    def test_register_hashes_password_and_defaults_to_nurse(self):
        r = self.client.post(reverse("signup"), self.data, follow=True)
        self.assertRedirects(r, reverse("login"))
        self.assertContains(r, "Account created")
        u = CustomUser.objects.get(username="ana")
        self.assertNotEqual(u.password, PW)
        self.assertEqual(u.role, CustomUser.Role.NURSE)
        self.assertFalse(u.is_staff)

    def test_role_cannot_be_chosen_at_signup(self):
        self.client.post(reverse("signup"), {**self.data, "role": "ADMIN"})
        self.assertEqual(CustomUser.objects.get(username="ana").role, CustomUser.Role.NURSE)

    def test_invalid_input_rejected(self):
        for bad, text in (({"password2": "different"}, "didn"), ({"email": "nope"}, "valid email"),
                          ({"contact_number": "abc"}, "valid contact number")):
            r = self.client.post(reverse("signup"), {**self.data, **bad})
            self.assertContains(r, text)
        self.assertEqual(CustomUser.objects.count(), 0)
        self.assertContains(self.client.post(reverse("signup"), {}), "This field is required")

    def test_duplicate_email_case_insensitive(self):
        make_user("first", email="dup@school.test")
        r = self.client.post(reverse("signup"), {**self.data, "email": "DUP@school.test"})
        self.assertContains(r, "already exists")
        self.assertEqual(CustomUser.objects.count(), 1)

    def test_password_rules_shown_as_html_list(self):
        self.assertContains(self.client.get(reverse("signup")), "<ul>")


class LoginLogoutTests(TestCase):
    def setUp(self):
        self.nurse = make_user("nina")

    def test_login_with_username_and_email(self):
        for ident in ("nina", "NINA@school.test"):
            self.client.logout()
            r = self.client.post(reverse("login"), {"username": ident, "password": PW})
            self.assertRedirects(r, reverse("dashboard"), fetch_redirect_response=False)

    def test_invalid_credentials_show_error(self):
        r = self.client.post(reverse("login"), {"username": "nina", "password": "wrong"})
        self.assertContains(r, "don")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_inactive_user_cannot_login(self):  # BR-15
        self.nurse.is_active = False
        self.nurse.save()
        self.client.post(reverse("login"), {"username": "nina", "password": PW})
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_is_post_only(self):
        self.client.login(username="nina", password=PW)
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        self.assertIn("_auth_user_id", self.client.session)
        self.assertRedirects(self.client.post(reverse("logout")), reverse("login"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_protected_pages_redirect_to_login(self):
        for name in ("dashboard", "nurse_dashboard", "admin_dashboard", "profile", "profile_edit", "password_change"):
            url = reverse(name)
            self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}", msg_prefix=name)

    def test_password_reset_pages_are_not_exposed(self):
        self.assertEqual(self.client.get("/accounts/password_reset/").status_code, 404)

    def test_inactive_user_sees_pending_message(self):
        self.nurse.is_active = False
        self.nurse.save()
        r = self.client.post(reverse("login"), {"username": "nina", "password": PW})
        self.assertContains(r, "inactive")
        self.assertNotIn("_auth_user_id", self.client.session)


class RoleDashboardTests(TestCase):
    def setUp(self):
        self.nurse = make_user("nina")
        self.admin = make_user("adam", role=CustomUser.Role.ADMIN)

    def test_each_role_goes_to_own_dashboard_and_is_blocked_from_the_other(self):
        self.client.login(username="nina", password=PW)
        self.assertRedirects(self.client.get(reverse("dashboard")), reverse("nurse_dashboard"))
        self.assertEqual(self.client.get(reverse("admin_dashboard")).status_code, 403)
        self.client.login(username="adam", password=PW)
        self.assertRedirects(self.client.get(reverse("dashboard")), reverse("admin_dashboard"))
        self.assertEqual(self.client.get(reverse("nurse_dashboard")).status_code, 403)

    def test_createsuperuser_gets_admin_role(self):
        call_command("createsuperuser", interactive=False, username="root", email="root@school.test", verbosity=0)
        self.assertEqual(CustomUser.objects.get(username="root").role, CustomUser.Role.ADMIN)

    def test_iss01_admin_role_is_staff_and_can_open_user_admin(self):
        self.assertTrue(self.admin.is_staff)
        self.assertFalse(self.nurse.is_staff)
        self.client.login(username="adam", password=PW)
        self.assertEqual(self.client.get("/admin/accounts/customuser/").status_code, 200)

    def test_iss01_promoting_and_demoting_updates_staff(self):
        self.nurse.role = CustomUser.Role.ADMIN
        self.nurse.save()
        self.assertTrue(CustomUser.objects.get(pk=self.nurse.pk).is_staff)
        self.nurse.role = CustomUser.Role.NURSE
        self.nurse.save()
        self.assertFalse(CustomUser.objects.get(pk=self.nurse.pk).is_staff)

    def test_nurse_cannot_open_user_admin(self):
        self.client.login(username="nina", password=PW)
        self.assertEqual(self.client.get("/admin/accounts/customuser/").status_code, 302)  # sent to admin login


class ProfileTests(TestCase):
    def setUp(self):
        self.nurse = make_user("nina")
        self.other = make_user("omar")
        self.client.login(username="nina", password=PW)

    def edit(self, **kw):
        data = {"first_name": "N", "last_name": "R", "email": "nina@school.test", "contact_number": ""}
        return self.client.post(reverse("profile_edit"), {**data, **kw})

    def test_view_own_profile_only(self):
        r = self.client.get(reverse("profile"))
        self.assertContains(r, "nina@school.test")
        self.assertNotContains(r, "omar@school.test")
        self.assertEqual(self.client.get("/accounts/profile/%d/" % self.other.pk).status_code, 404)

    def test_update_profile_and_email_rules(self):
        r = self.edit(first_name="Nina", email="nina.new@school.test", contact_number="0917 123 4567")
        self.assertRedirects(r, reverse("profile"))
        self.nurse.refresh_from_db()
        self.assertEqual(self.nurse.email, "nina.new@school.test")
        self.assertContains(self.edit(email="OMAR@school.test"), "already exists")
        self.assertContains(self.edit(contact_number="call me"), "valid contact number")

    def test_photo_upload_and_size_limit(self):
        buf = io.BytesIO()
        Image.new("RGB", (10, 10), "teal").save(buf, "PNG")
        ok = SimpleUploadedFile("a.png", buf.getvalue(), content_type="image/png")
        self.assertRedirects(self.edit(profile_photo=ok), reverse("profile"))
        big = SimpleUploadedFile("b.png", buf.getvalue() + b"0" * (5 * 1024 * 1024), content_type="image/png")
        self.assertContains(self.edit(profile_photo=big), "5MB")

    def test_iss06_change_password(self):
        r = self.client.post(reverse("password_change"), {
            "old_password": "wrong", "new_password1": "An0ther-Pass-5512", "new_password2": "An0ther-Pass-5512"})
        self.assertContains(r, "incorrect")
        r = self.client.post(reverse("password_change"), {
            "old_password": PW, "new_password1": "An0ther-Pass-5512", "new_password2": "An0ther-Pass-5512"}, follow=True)
        self.assertContains(r, "password was changed")
        self.client.logout()
        self.assertTrue(self.client.login(username="nina", password="An0ther-Pass-5512"))

    def test_iss09_new_account_needs_approval(self):
        self.client.logout()  # setUp logs in as a nurse; sign-up is only for logged-out visitors
        self.client.post(reverse("signup"), {
            "first_name": "New", "last_name": "Nurse", "username": "newnurse",
            "email": "new@example.com", "contact_number": "",
            "password1": "Str0ng-pass-123", "password2": "Str0ng-pass-123",
        })
        user = CustomUser.objects.get(username="newnurse")
        self.assertFalse(user.is_active)
        self.assertFalse(self.client.login(username="newnurse", password="Str0ng-pass-123"))
        user.is_active = True
        user.save()
        self.assertTrue(self.client.login(username="newnurse", password="Str0ng-pass-123"))

    def test_iss02_media_requires_login_but_not_debug(self):
        import pathlib, tempfile
        from django.test import override_settings
        CustomUser.objects.create_user("pic", "pic@example.com", "Str0ng-pass-123")
        self.client.logout()  # setUp logs in as a nurse; this test starts anonymous
        with tempfile.TemporaryDirectory() as tmp, override_settings(MEDIA_ROOT=tmp, DEBUG=False):
            pathlib.Path(tmp, "profiles").mkdir()
            pathlib.Path(tmp, "profiles", "a.txt").write_text("x")
            url = "/media/profiles/a.txt"
            self.assertEqual(self.client.get(url).status_code, 302)  # anonymous: sent to login
            self.client.login(username="pic", password="Str0ng-pass-123")
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200)
            r.close()  # release the file so Windows can delete the temp folder
