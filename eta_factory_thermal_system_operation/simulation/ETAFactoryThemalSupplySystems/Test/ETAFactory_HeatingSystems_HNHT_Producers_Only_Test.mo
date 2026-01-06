within ETAFactoryThemalSupplySystems.Test;
model ETAFactory_HeatingSystems_HNHT_Producers_Only_Test
  extends ThermalSystemsControlLib.BaseClasses.Icons.Test_Icon;
  Modelica.Blocks.Sources.Sine ambient_temperature(
    amplitude=15,
    f=1/(24*60*60),
    offset=10) annotation (Placement(transformation(extent={{-40,2},{-20,22}})));
  Modelica.Blocks.Sources.Pulse HeatExchanger1(
    amplitude=-50,
    width=20,
    period(displayUnit="h") = 43200,
    startTime(displayUnit="h") = 900)                                                         annotation (Placement(transformation(extent={{-72,-62},{-52,-42}})));
  Modelica.Blocks.Sources.Pulse MassFlowHeatExchanger1(
    amplitude=1.4,
    width=20,
    period(displayUnit="h") = 43200,
    startTime(displayUnit="h") = 900)                                                                 annotation (Placement(transformation(extent={{-72,-98},{-52,-78}})));
  ETAFactory_HeatingSystems_HNHT_Producers_Only eTAFactory_HeatingSystems_HNHT_Producers_Only(
    T_start=313.15,
    BufferStorage_T_start_lower=323.15,
    BufferStorage_T_start_mid=328.15,
    BufferStorage_T_start_upper=333.15,
    CondensingBoilerSystem_dp_nominal(displayUnit="bar"),
    VSIStorageSystem_dp_nominal(displayUnit="bar") = 50000,
    VSIStorageSystem_n_Seg=14,
    BufferStorage_n_Seg=7,
    redeclare package Medium = ThermalSystemsControlLib.BaseClasses.Media.Water,
    use_PressureLoss=true)                                                                    annotation (Placement(transformation(
        extent={{-10,-10},{10,10}},
        rotation=270,
        origin={70,8})));
  Modelica.Blocks.Sources.RealExpression realExpression(y=1) annotation (Placement(transformation(extent={{40,34},{60,54}})));
  Modelica.Blocks.Sources.RealExpression realExpression1(y=0) annotation (Placement(transformation(extent={{46,52},{66,72}})));
  Modelica.Blocks.Sources.Pulse CMS(
    amplitude=0,
    width=10,
    period(displayUnit="h") = 21600,
    startTime(displayUnit="h"))                                                    annotation (Placement(transformation(extent={{-98,12},{-78,32}})));
  Modelica.Blocks.Sources.Pulse MassFlow_CMS(
    amplitude=0,
    width=10,
    period(displayUnit="h") = 21600)                                                        annotation (Placement(transformation(extent={{-86,-20},{-66,0}})));
  Modelica.Blocks.Sources.Pulse StaticHeating(amplitude=-5, period(displayUnit="h") = 1440)  annotation (Placement(transformation(extent={{-80,74},{-60,94}})));
  Modelica.Blocks.Sources.Pulse static_heating_mass_flow(
    amplitude=0.5,
    period(displayUnit="h") = 1440,
    offset=0)                                                                                           annotation (Placement(transformation(extent={{-70,42},{-50,62}})));
equation
  connect(eTAFactory_HeatingSystems_HNHT_Producers_Only.T_ambient, ambient_temperature.y) annotation (Line(points={{58,10},{-16,10},{-16,12},{-19,12}},
                                                                                                                                               color={0,0,127}));
  connect(realExpression1.y, eTAFactory_HeatingSystems_HNHT_Producers_Only.bProductionModeActivated) annotation (Line(points={{67,62},{78,62},{78,20}}, color={0,0,127}));
  connect(realExpression.y, eTAFactory_HeatingSystems_HNHT_Producers_Only.bHeatingModeActivated) annotation (Line(points={{61,44},{72,44},{72,20}}, color={0,0,127}));
  connect(eTAFactory_HeatingSystems_HNHT_Producers_Only.fVolumeFlow_HeatExchanger1, MassFlowHeatExchanger1.y) annotation (Line(points={{58,-6},{-46,-6},{-46,-88},{-51,-88}}, color={0,0,127}));
  connect(eTAFactory_HeatingSystems_HNHT_Producers_Only.fHeatFlowRate_HeatExchanger1, HeatExchanger1.y) annotation (Line(points={{58,-2},{-50,-2},{-50,-38},{-48,-38},{-48,-52},{-51,-52}}, color={0,0,127}));
  connect(eTAFactory_HeatingSystems_HNHT_Producers_Only.fVolumeFlow_CentralMachineHeating, MassFlow_CMS.y) annotation (Line(points={{58,2},{46,2},{46,28},{-62,28},{-62,-10},{-65,-10}}, color={0,0,127}));
  connect(eTAFactory_HeatingSystems_HNHT_Producers_Only.fHeatFlowRate_CentralMachineHeating, CMS.y) annotation (Line(points={{58,6},{50,6},{50,30},{-72,30},{-72,22},{-77,22}}, color={0,0,127}));
  connect(eTAFactory_HeatingSystems_HNHT_Producers_Only.fHeatFlowRate_StaticHeating, StaticHeating.y) annotation (Line(points={{58,18},{58,30},{82,30},{82,84},{-59,84}}, color={0,0,127}));
  connect(static_heating_mass_flow.y, eTAFactory_HeatingSystems_HNHT_Producers_Only.fVolumeFlow_StaticHeating) annotation (Line(points={{-49,52},{30,52},{30,26},{52,26},{52,14},{58,14}}, color={0,0,127}));
  annotation (experiment(
      StopTime=86400,
      __Dymola_NumberOfIntervals=5000,
      __Dymola_Algorithm="Dassl"), __Dymola_experimentFlags(Advanced(IncludeFunctionContext=true, SetPrintEvent=true)));
end ETAFactory_HeatingSystems_HNHT_Producers_Only_Test;
