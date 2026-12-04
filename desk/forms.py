from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User
from .models import (Equipment, Incident, InventoryItem, MaintenanceTicket, Profile,
                     ResearchProject, ResearchUpdate, Station, WeatherReading)


class StyledForm:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', 'form-input')
            if isinstance(field.widget, forms.Textarea):
                field.widget.attrs.setdefault('rows', 4)


class StyledAuthenticationForm(StyledForm, AuthenticationForm):
    pass


class StationForm(StyledForm, forms.ModelForm):
    class Meta:
        model = Station
        fields = ['name', 'region', 'description', 'status', 'capacity']


class InventoryForm(StyledForm, forms.ModelForm):
    class Meta:
        model = InventoryItem
        fields = ['station', 'name', 'category', 'unit', 'quantity', 'minimum_stock']

    def __init__(self, *args, stations=None, **kwargs):
        super().__init__(*args, **kwargs)
        if stations is not None:
            self.fields['station'].queryset = stations


class StockForm(StyledForm, forms.Form):
    action = forms.ChoiceField(choices=[('IN', 'Receive stock'), ('OUT', 'Consume stock')])
    quantity = forms.DecimalField(min_value=0.01, decimal_places=2, max_digits=12)
    notes = forms.CharField(max_length=250, required=False)


class EquipmentForm(StyledForm, forms.ModelForm):
    class Meta:
        model = Equipment
        fields = ['station', 'name', 'asset_code', 'category', 'status', 'serial_number', 'last_serviced', 'next_service', 'notes']
        widgets = {'last_serviced': forms.DateInput(attrs={'type': 'date'}), 'next_service': forms.DateInput(attrs={'type': 'date'})}

    def __init__(self, *args, stations=None, **kwargs):
        super().__init__(*args, **kwargs)
        if stations is not None:
            self.fields['station'].queryset = stations


class TicketForm(StyledForm, forms.ModelForm):
    class Meta:
        model = MaintenanceTicket
        fields = ['equipment', 'title', 'description', 'priority']

    def __init__(self, *args, stations=None, **kwargs):
        super().__init__(*args, **kwargs)
        if stations is not None:
            self.fields['equipment'].queryset = Equipment.objects.filter(station__in=stations)


class ResearchProjectForm(StyledForm, forms.ModelForm):
    class Meta:
        model = ResearchProject
        fields = ['station', 'title', 'field', 'lead', 'description', 'start_date', 'end_date', 'status']
        widgets = {'start_date': forms.DateInput(attrs={'type': 'date'}), 'end_date': forms.DateInput(attrs={'type': 'date'})}

    def __init__(self, *args, stations=None, **kwargs):
        super().__init__(*args, **kwargs)
        if stations is not None:
            self.fields['station'].queryset = stations
        self.fields['lead'].queryset = User.objects.filter(is_active=True, profile__role='SCIENTIST').order_by('first_name', 'username')
        if stations is not None:
            self.fields['lead'].queryset = self.fields['lead'].queryset.filter(profile__station__in=stations)

    def clean(self):
        data = super().clean()
        station, lead = data.get('station'), data.get('lead')
        if station and lead and lead.profile.station_id != station.id:
            self.add_error('lead', 'The lead scientist must belong to the selected station.')
        if data.get('end_date') and data.get('start_date') and data['end_date'] < data['start_date']:
            self.add_error('end_date', 'End date cannot be earlier than start date.')
        return data


class ResearchUpdateForm(StyledForm, forms.ModelForm):
    class Meta:
        model = ResearchUpdate
        fields = ['progress', 'notes']
        widgets = {'progress': forms.NumberInput(attrs={'min': 0, 'max': 100})}


class IncidentForm(StyledForm, forms.ModelForm):
    class Meta:
        model = Incident
        fields = ['station', 'title', 'category', 'severity', 'description']

    def __init__(self, *args, stations=None, **kwargs):
        super().__init__(*args, **kwargs)
        if stations is not None:
            self.fields['station'].queryset = stations


class WeatherForm(StyledForm, forms.ModelForm):
    class Meta:
        model = WeatherReading
        fields = ['station', 'temperature', 'wind_speed', 'humidity', 'condition', 'recorded_at']
        widgets = {'recorded_at': forms.DateTimeInput(attrs={'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M')}

    def __init__(self, *args, stations=None, **kwargs):
        super().__init__(*args, **kwargs)
        if stations is not None:
            self.fields['station'].queryset = stations
        self.fields['recorded_at'].input_formats = ['%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M:%S']


class CreateUserForm(StyledForm, UserCreationForm):
    email = forms.EmailField(required=True)
    role = forms.ChoiceField(choices=Profile.ROLES)
    station = forms.ModelChoiceField(queryset=Station.objects.all(), required=False)
    designation = forms.CharField(max_length=120, required=False)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ['username', 'first_name', 'last_name', 'email', 'password1', 'password2']

    def clean(self):
        data = super().clean()
        if data.get('role') != 'ADMIN' and not data.get('station'):
            self.add_error('station', 'A station is required for non-admin accounts.')
        return data

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            profile, _ = Profile.objects.get_or_create(user=user)
            profile.role = self.cleaned_data['role']
            profile.station = self.cleaned_data.get('station') if profile.role != 'ADMIN' else None
            profile.designation = self.cleaned_data.get('designation', '')
            profile.save()
        return user


class EditUserForm(StyledForm, forms.ModelForm):
    role = forms.ChoiceField(choices=Profile.ROLES)
    station = forms.ModelChoiceField(queryset=Station.objects.all(), required=False)
    designation = forms.CharField(max_length=120, required=False)

    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email', 'is_active']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields['role'].initial = self.instance.profile.role
            self.fields['station'].initial = self.instance.profile.station
            self.fields['designation'].initial = self.instance.profile.designation

    def clean(self):
        data = super().clean()
        if data.get('role') != 'ADMIN' and not data.get('station'):
            self.add_error('station', 'A station is required for non-admin accounts.')
        return data

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            profile, _ = Profile.objects.get_or_create(user=user)
            profile.role = self.cleaned_data['role']
            profile.station = self.cleaned_data.get('station') if profile.role != 'ADMIN' else None
            profile.designation = self.cleaned_data.get('designation', '')
            profile.save()
        return user
