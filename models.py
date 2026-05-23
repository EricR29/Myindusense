from sqlalchemy import Column, Integer, String, Float, DateTime, Boolean, ForeignKey, Text, MetaData, func
from sqlalchemy.orm import declarative_base, relationship

# Définition des métadonnées pour supporter les schémas
metadata = MetaData()
Base = declarative_base(metadata=metadata)

# ==========================================
# COUCHE BRONZE (Données Brutes / Tout en String)
# ==========================================

class BronzeMachine(Base):
    __tablename__ = "machine"
    __table_args__ = {"schema": "bronze"}
    
    machine_code = Column(String(16), primary_key=True)
    commissioning_date = Column(String(32))
    max_daily_capacity = Column(String(16))
    model = Column(String(32))
    production_line = Column(String(16))
    location = Column(String(16))
    criticality = Column(String(8))
    is_active = Column(String(8))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

class BronzeTemperature(Base):
    __tablename__ = "temperature"
    __table_args__ = {"schema": "bronze"}
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    machine_id = Column(String(32))
    timestamp = Column(String(64))
    temperature = Column(String(32))

class BronzePressure(Base):
    __tablename__ = "pression"
    __table_args__ = {"schema": "bronze"}
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    machine_id = Column(String(32))
    timestamp = Column(String(64))
    pressure_bar = Column(String(32))

class BronzeIncident(Base):
    __tablename__ = "incidents"
    __table_args__ = {"schema": "bronze"}
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    incident_id = Column(String(32))
    date = Column(String(32))
    time = Column(String(32))
    operator_name = Column(String(64))
    machine_id = Column(String(32))
    severity = Column(String(8))
    operator_badge = Column(String(64))
    comment = Column(Text)
    shift = Column(String(16))

# ==========================================
# COUCHE SILVER (Données Nettoyées et Typées)
# ==========================================

class SilverMachine(Base):
    __tablename__ = "machine"
    __table_args__ = {"schema": "silver"}
    
    machine_code = Column(String(16), primary_key=True)
    commissioning_date = Column(DateTime)
    max_daily_capacity = Column(Integer)
    model = Column(String(32))
    production_line = Column(String(16))
    location = Column(String(16))
    criticality = Column(String(8))
    is_active = Column(Boolean)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

class SilverTemperature(Base):
    __tablename__ = "temperature"
    __table_args__ = {"schema": "silver"}
    
    machine_id = Column(String(16), ForeignKey("silver.machine.machine_code"), primary_key=True)
    timestamp = Column(DateTime(timezone=True), primary_key=True)
    temperature_celsius = Column(Float)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class SilverPressure(Base):
    __tablename__ = "pression"
    __table_args__ = {"schema": "silver"}
    
    machine_id = Column(String(16), ForeignKey("silver.machine.machine_code"), primary_key=True)
    timestamp = Column(DateTime(timezone=True), primary_key=True)
    pressure_bar = Column(Float)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class SilverIncident(Base):
    __tablename__ = "incidents"
    __table_args__ = {"schema": "silver"}
    
    incident_id = Column(String(32), primary_key=True)
    incident_datetime = Column(DateTime(timezone=True))
    operator_pseudonym = Column(String(64))
    machine_id = Column(String(16), ForeignKey("silver.machine.machine_code"))
    severity = Column(Integer)
    operator_badge_hash = Column(String(64))
    comment = Column(Text)
    shift = Column(String(16))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

# ==========================================
# COUCHE GOLD (Features pour ML)
# ==========================================

class GoldMachineFeatures(Base):
    __tablename__ = "machine_features"
    __table_args__ = {"schema": "gold"}
    
    machine_id = Column(String(16), primary_key=True)
    timestamp = Column(DateTime(timezone=True), primary_key=True)
    
    # Features (exemples)
    temp_rolling_mean_3h = Column(Float)
    press_rolling_std_3h = Column(Float)
    
    # Targets
    target_1h = Column(Integer)
    target_3h = Column(Integer)
    target_6h = Column(Integer)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
